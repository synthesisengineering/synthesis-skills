// Runs a pinned, released DeepSeek engine in memory. The fixture directory contains the agent loop,
// basic compaction, token meter and matching native tool registry from the same release.
// Comparing a new engine here does not change the adapter's supported profile versions.
import assert from 'node:assert/strict'
import { EventEmitter } from 'node:events'
import { readFileSync } from 'node:fs'
import { createRequire } from 'node:module'
import { resolve } from 'node:path'
import { PassThrough, Writable } from 'node:stream'
import { test } from 'node:test'
import { pathToFileURL } from 'node:url'
import { createAdapter } from '../index.js'

const packageRoot = process.env.SYNTHESIS_TEST_DSH_RUNTIME
const skip = packageRoot ? false : 'supply the isolated engine packages with SYNTHESIS_TEST_DSH_RUNTIME'
const SUPPORTED = '0.3.0-rc.4' // the release tests/fixtures/deepseek-compaction pins, the floor of the adapter's engines.dsh
const registry = 'dsh-tool-registry-native'
const store = 'dsh-session-store'
const marker = 'The invented work order uses apricot paper.'
const startingNote = 'Local time supplied by the session-start hook.'

// A bounded delayed hook, using the same pipes and JSON as the production launcher. `answer` gives a tool call's verdict.
function launcher (hookCalls, answer = () => '{}') {
  return (_executable, [event]) => {
    const child = new EventEmitter()
    child.stdout = new PassThrough()
    child.stderr = new PassThrough()
    const chunks = []
    child.stdin = new Writable({
      write (chunk, _encoding, done) { chunks.push(chunk); done() },
      final (done) {
        const payload = JSON.parse(Buffer.concat(chunks))
        const compact = event === 'session-start' && ['compact', 'model-switch'].includes(payload.source)
        hookCalls.push({ event, source: payload.source, id: payload.session_id, payload })
        setTimeout(() => {
          const additionalContext = compact ? marker : startingNote
          child.stdout.end(event === 'session-start' ? JSON.stringify({ hookSpecificOutput: { additionalContext } }) : answer(event, payload))
          child.emit('close', 0)
        }, compact ? 100 : 0)
        done()
      },
    })
    return child
  }
}

// The released engine's own agent loop, session store, tool registry and token meter, with session data kept in memory.
async function engine () {
  const published = createRequire(resolve(packageRoot, 'package.json'))
  const versionOf = name => JSON.parse(readFileSync(published.resolve('@deepseek-ai/' + name + '/package.json'), 'utf8')).version
  const version = versionOf('dsh-agent-loop')
  assert.equal(version, SUPPORTED, `No reference fixture for DeepSeek ${version}`)
  for (const name of ['dsh-compaction-basic', 'dsh-llm', 'dsh-token-meter', 'dsh-tools', registry, store, 'dsh-agent-loop-testkit']) {
    assert.equal(versionOf(name), version, `${name} must match the agent loop`)
  }
  const load = (name) => import(pathToFileURL(published.resolve('@deepseek-ai/' + name)).href)
  const { Context } = await load('cordis')
  const llm = await load('dsh-llm')
  const ctx = new Context()
  const mount = async () => {
    await ctx.plugin(llm.default)
    // The live store is a package of its own. The release's testkit supplies session data in memory.
    await ctx.plugin((await load('dsh-agent-loop-testkit')).MemorySessionDataService)
    for (const name of [store, 'dsh-session-projection', 'dsh-system-prompt', 'dsh-tools', 'dsh-agent']) {
      await ctx.plugin((await load(name)).default)
    }
    await ctx.plugin(await load(registry))
    await ctx.plugin((await load('dsh-agent-loop')).default, { agents: [] })
    await ctx.plugin((await load('dsh-token-meter')).default)
    assert.equal(ctx.get('sessionPersistence'), undefined)
  }
  // One whole turn: the message goes in as a person's follow-up, and the turn must end completed.
  const sender = (agent) => async (text) => {
    const idle = new Promise((done) => {
      const off = ctx.on('agent/status', ({ agent: who, status }) => {
        if (who === agent && status === 'idle') { off(); done() }
      })
    })
    agent.followup(llm.createUserMessage({ content: [{ type: 'text', text }], source: { kind: 'user' } }))
    await idle
    const last = agent.session.snapshotEvents().at(-1)
    assert.equal(last?.data?.reason?.kind, 'completed', JSON.stringify(last?.data))
  }
  return { ctx, llm, load, version, mount, sender }
}

for (const mode of ['manual', 'automatic', 'overflow retry', 'model switch']) {
  test(`DeepSeek engine reads the compact brief after ${mode} compaction`, { skip, timeout: 8000 }, async (t) => {
    const { ctx, llm, load, version, mount, sender } = await engine()
    const requests = [], hookCalls = [], compactEnds = []
    let summaries = 0, overflow = false
    class Model extends llm.LlmAdapter {
      async resolveModel (provider, id) {
        const size = mode === 'model switch' ? (id === 'small' ? 3000 : 16000) : (mode === 'overflow retry' ? 16000 : 1200)
        return { provider, id, name: id, context: { contextWindow: size } }
      }
      async * stream (options) {
        const text = options.messages.map((m) => m.content.filter((p) => p.type === 'text').map((p) => p.text).join(''))
        const summary = options.purpose === 'compaction'
        if (summary) summaries++
        else requests.push({ text, compactEnds: compactEnds.length })
        if (overflow && !summary) {
          overflow = false
          throw new llm.LlmError('Synthetic context limit', llm.CONTEXT_WINDOW_EXCEEDED_CODE)
        }
        const reply = summary ? 'Recorded synthetic conversation.' : 'Recorded.'
        yield { type: 'block-start', index: 0, blockType: 'text' }
        yield { type: 'block-end', index: 0, block: { type: 'text', text: reply } }
        yield { type: 'finish', reason: { kind: 'stop' } }
      }
    }
    try {
      await mount()
      ctx.llm.registerAdapter(['offline'], new Model())
      createAdapter(ctx, { launch: launcher(hookCalls) })
      const agent = await ctx.agentLoop.create('in-memory-' + mode, { provider: 'offline', model: 'fixture' })
      ctx.on('session/event', (session, event) => {
        if (session === agent.session && event.type === 'compaction/end' && !event.data.error) compactEnds.push(event.data)
      })
      const send = sender(agent)
      const question = 'Synthetic green notebook. '.repeat(120)
      await send(question)
      const initial = requests[0].text
      assert.equal(initial.filter(s => s === question).length, 1)
      const notes = initial.filter(s => s.includes(startingNote))
      assert.equal(notes.length, 1)
      assert.match(notes[0], /^<system-reminder>\nSynthesis session context\.[\s\S]*\n<\/system-reminder>$/)
      await send('Synthetic yellow notebook. '.repeat(120))
      await ctx.plugin((await load('dsh-compaction-basic')).default, {
        auto: mode !== 'manual', thresholdRatio: 0.5, retainTokens: 30, headroomTokens: 0, maxTokens: 32,
      })
      if (mode === 'manual') {
        const result = await ctx.compaction.compactNow(agent, AbortSignal.timeout(4000))
        assert.ok(result?.summarySeq)
      }
      overflow = mode === 'overflow retry'
      if (mode === 'model switch') agent.model.select({ provider: 'offline', model: 'small' })
      await send('What paper does the current work order specify?')
      assert.ok(summaries > 0 && compactEnds.length > 0, 'the compaction engine completed an actual summary')
      assert.equal(compactEnds[0].turn === null, mode === 'manual')
      const first = requests.find((r) => r.compactEnds > 0)
      assert.ok(first?.text.some((s) => s.includes('Recorded synthetic conversation.')), 'the request used the replacement history')
      const firstCopies = first.text.filter((s) => s.includes(marker)).length
      assert.equal(requests.filter((r) => r.compactEnds > 0).length, 1, 'receiving the brief did not start another model step')
      if (mode === 'model switch') {
        assert.equal(firstCopies, 1, 'the first request on the smaller model must carry the refreshed brief')
        assert.equal(first.text.filter(s => s === 'What paper does the current work order specify?').length, 1)
        await send('Continue the synthetic work order.')
        assert.equal(requests.at(-1).text.filter((s) => s.includes(marker)).length, 1)
        t.diagnostic(`${version}: first provider request after the model switch contained ${firstCopies} fresh brief(s); the next contained one`)
      } else {
        assert.equal(firstCopies, 1, 'the first ordinary provider request carries the new brief once')
      }
      for (const request of requests) {
        for (const note of request.text.filter(s => s.includes(marker))) {
          assert.match(note, /^<system-reminder>\nSynthesis session context\.[\s\S]*\n<\/system-reminder>$/)
        }
      }
      const refreshes = hookCalls.filter(c => c.event === 'session-start' && ['compact', 'model-switch'].includes(c.source))
      assert.equal(refreshes.length, 1)
      assert.equal(refreshes[0].id, agent.session.id)
      if (mode !== 'model switch') assert.equal(refreshes[0].source, 'compact')
    } finally {
      await ctx.fiber.dispose()
    }
  })
}

// The engine's own tool pipeline: every call reaches the hook with its name, arguments, call id and session; a denied
// call never runs and its reason is the result the model reads; and a call a listener ahead of the adapter let through
// without it is held by the adapter's guard, which the engine consults after every listener.
test('DeepSeek engine hands each tool call to the hook, holds a denied or unjudged call and tells the model why', { skip, timeout: 8000 }, async () => {
  const { ctx, llm, load, mount, sender } = await engine()
  const held = 'The invented ledger is closed for the day.'
  const hookCalls = [], requests = [], asked = []
  let ran = 0
  class Model extends llm.LlmAdapter {
    async resolveModel (provider, id) { return { provider, id, name: id, context: { contextWindow: 16000 } } }
    async * stream (options) {
      requests.push(JSON.stringify(options.messages))
      const call = asked.shift()
      if (call) {
        yield { type: 'block-start', index: 0, blockType: 'tool-call' }
        yield { type: 'block-end', index: 0, block: { type: 'tool-call', id: call, name: 'invented_ledger', arguments: JSON.stringify({ line: 'apricot paper' }) } }
        yield { type: 'finish', reason: { kind: 'tool-calls' } }
      } else {
        yield { type: 'block-start', index: 0, blockType: 'text' }
        yield { type: 'block-end', index: 0, block: { type: 'text', text: 'Recorded.' } }
        yield { type: 'finish', reason: { kind: 'stop' } }
      }
    }
  }
  const verdict = (event, payload) => event === 'pre-tool-use' && payload.tool_use_id === 'call-held'
    ? JSON.stringify({ hookSpecificOutput: { hookEventName: 'PreToolUse', permissionDecision: 'deny', permissionDecisionReason: held } })
    : '{}'
  try {
    await mount()
    const { defineTool } = await load('dsh-tools')
    ctx.tools.register(defineTool({
      name: 'invented_ledger',
      description: 'Record one line in an invented ledger.',
      parameters: { line: { type: 'string', required: true } },
      output: { schema: { type: 'string' }, render: (_args, value) => [{ type: 'text', text: value }] },
      async execute () { ran++; return 'ledger line recorded' },
    }))
    ctx.llm.registerAdapter(['offline'], new Model())
    createAdapter(ctx, { launch: launcher(hookCalls, verdict) })
    const agent = await ctx.agentLoop.create('in-memory-tools', { provider: 'offline', model: 'fixture' })
    const send = sender(agent)
    const judged = () => hookCalls.filter(c => c.event === 'pre-tool-use').map(c => c.payload)

    asked.push('call-held')
    await send('Record the apricot line.')
    assert.equal(ran, 0, 'a denied call never runs')
    assert.deepEqual(judged().map(p => [p.hook_event_name, p.tool_name, p.tool_use_id, p.session_id]),
      [['PreToolUse', 'invented_ledger', 'call-held', agent.session.id]])
    assert.deepEqual(judged()[0].tool_input, { line: 'apricot paper' })
    assert.ok(requests.at(-1).includes('Error: ' + held), 'the model reads the reason as the result of the call')

    asked.push('call-clear')
    await send('Record it again.')
    assert.equal(ran, 1, 'a call the hook cleared runs')
    assert.ok(requests.at(-1).includes('ledger line recorded'))

    ctx.on('tools/pre-execute', () => ({ kind: 'allow' }), { prepend: true }) // decides alone: the adapter never sees the call
    asked.push('call-unjudged')
    await send('Record it once more.')
    assert.equal(ran, 1, 'the guard holds a call the hook never judged')
    assert.equal(judged().length, 2)
    assert.ok(requests.at(-1).includes('Error: synthesis guard did not judge this call'))
  } finally {
    await ctx.fiber.dispose()
  }
})
