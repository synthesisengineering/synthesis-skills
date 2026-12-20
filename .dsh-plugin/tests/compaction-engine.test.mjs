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
const registries = {
  '0.2.2-rc.5': 'dsh-tool-executor-native',
  '0.2.3-alpha.3': 'dsh-tool-registry-native',
  '0.2.3-alpha.4': 'dsh-tool-registry-native',
}
const marker = 'The invented work order uses apricot paper.'
const startingNote = 'Local time supplied by the session-start hook.'

// A bounded delayed hook, using the same pipes and JSON as the production launcher.
function launcher (hookCalls) {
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
        hookCalls.push({ event, source: payload.source, id: payload.session_id })
        setTimeout(() => {
          const additionalContext = compact ? marker : startingNote
          child.stdout.end(event === 'session-start' ? JSON.stringify({ hookSpecificOutput: { additionalContext } }) : '{}')
          child.emit('close', 0)
        }, compact ? 100 : 0)
        done()
      },
    })
    return child
  }
}

for (const mode of ['manual', 'automatic', 'overflow retry', 'model switch']) {
  test(`DeepSeek engine reads the compact brief after ${mode} compaction`, { skip, timeout: 8000 }, async (t) => {
    const published = createRequire(resolve(packageRoot, 'package.json'))
    const versionOf = name => JSON.parse(readFileSync(published.resolve('@deepseek-ai/' + name + '/package.json'), 'utf8')).version
    const version = versionOf('dsh-agent-loop')
    const registry = registries[version]
    assert.ok(registry, `No reference fixture for DeepSeek ${version}`)
    const splitSession = version === '0.2.3-alpha.4'
    const store = splitSession ? 'dsh-session-store' : 'dsh-session'
    const pinned = ['dsh-compaction-basic', 'dsh-llm', 'dsh-token-meter', registry, store]
    if (splitSession) pinned.push('dsh-agent-loop-testkit')
    for (const name of pinned) {
      assert.equal(versionOf(name), version, `${name} must match the agent loop`)
    }
    const load = (name) => import(pathToFileURL(published.resolve('@deepseek-ai/' + name)).href)
    const { Context } = await load('cordis')
    const llm = await load('dsh-llm')
    const ctx = new Context()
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
      await ctx.plugin(llm.default)
      if (splitSession) {
        // Alpha.4 moved the live store into its own package. Its testkit supplies session data in memory.
        await ctx.plugin((await load('dsh-agent-loop-testkit')).MemorySessionDataService)
      }
      for (const name of [store, 'dsh-session-projection', 'dsh-system-prompt', 'dsh-tools', 'dsh-agent']) {
        await ctx.plugin((await load(name)).default)
      }
      await ctx.plugin(await load(registry))
      await ctx.plugin((await load('dsh-agent-loop')).default, { agents: [] })
      await ctx.plugin((await load('dsh-token-meter')).default)
      assert.equal(ctx.get('sessionPersistence'), undefined)
      ctx.llm.registerAdapter(['offline'], new Model())
      createAdapter(ctx, { launch: launcher(hookCalls) })
      const agent = await ctx.agentLoop.create('in-memory-' + mode, { provider: 'offline', model: 'fixture' })
      ctx.on('session/event', (session, event) => {
        if (session === agent.session && event.type === 'compaction/end' && !event.data.error) compactEnds.push(event.data)
      })
      const send = async (text) => {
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
