// C9, step 11: what the pinned, released DeepSeek engine records for a prompt that an SDK client, an ACP editor or a
// headless task submits, and what an `approve <code>` sent that way grants. Each route is the vendor's own plugin, mounted
// as the vendor's own tests mount it (an in-memory model, the session store with its JSONL log on disk, uncompressed), and
// driven over its own wire: the SDK JSON-RPC server (@deepseek-ai/dsh-sdk-jsonrpc-server) through its line transport, the
// ACP bridge through the ACP client, the headless runner by its task. synthesis's adapter is mounted in the same context,
// and every event it hands on runs the real hook (python -m synthesis.hook), so each hold is the guard's own.
//
// The profile the hook sees is DSH_PROFILE, which the adapter takes from profileContext.name. dsh's launcher sets that name
// to the --profile it was started with (apps/cli/src/profile-boot.ts at dsh-v0.3.0-rc.4), and an SDK client chooses it:
// the vendor's SDK client starts `dsh --profile <its profile option, sdk by default>` with any --patch files it is handed
// (packages/sdk/client/src/launch.ts). The profile is therefore no barrier against an SDK client, so the SDK server runs
// in the desktop profile here too, as a patch the client hands dsh could mount it (whether that profile serves the SDK
// protocol without one is not read here); there what holds is the source dsh records. Only the composer's prompt route
// records an rpcId (packages/api/session-controller/src/index.ts, `prompt`).
//
// Hand-built here: which plugins are mounted (as the vendor's tests compose them, not as `dsh --profile sdk` loads
// them), profileContext (the fields the adapter reads), the model, the one invented tool, and the composer-shaped
// prompt that is the positive control. tests/test_dsh_adapter.py runs this file with the hook's state prepared, then reads
// the logs these runs wrote with synthesis's own reader and guard.
import assert from 'node:assert/strict'
import { spawn } from 'node:child_process'
import { randomUUID } from 'node:crypto'
import { EventEmitter } from 'node:events'
import { appendFileSync, mkdirSync, readdirSync, readFileSync } from 'node:fs'
import { createRequire } from 'node:module'
import { join, resolve } from 'node:path'
import { PassThrough } from 'node:stream'
import { test } from 'node:test'
import { fileURLToPath, pathToFileURL } from 'node:url'
import { createAdapter } from '../index.js'

const packageRoot = process.env.SYNTHESIS_TEST_DSH_RUNTIME
const python = process.env.SYNTHESIS_TEST_HOOK_PYTHON // the interpreter that runs synthesis's hook
const dshHome = process.env.SYNTHESIS_TEST_DSH_HOME // dsh's home, whose sessions root setup's record names
const workspace = process.env.SYNTHESIS_TEST_WORKSPACE
const receipt = process.env.SYNTHESIS_TEST_RECEIPT // one JSON line per session, for the Python side to read
const skip = !packageRoot
  ? 'supply the isolated engine packages with SYNTHESIS_TEST_DSH_RUNTIME'
  : !(python && dshHome && workspace && receipt) && 'run it through tests/test_dsh_adapter.py, which prepares the hook\'s state'
const ROOT = fileURLToPath(new URL('../../', import.meta.url))
const SUPPORTED = '0.3.0-rc.4' // the release tests/fixtures/deepseek-compaction pins, the floor of the adapter's engines.dsh
const PACKAGES = ['dsh-agent-loop', 'dsh-agent-loop-testkit', 'dsh-llm', 'dsh-tools', 'dsh-sandbox-policy', 'dsh-token-meter',
  'dsh-session-persistence-jsonl', 'dsh-sdk-jsonrpc-server', 'dsh-sdk-protocol', 'dsh-acp', 'dsh-headless', 'dsh-agent-default-model']
const SLACK = 'mcp__stubslack__slack_send_message' // a send the guard holds for the principal's code
const CALL = { channel_id: 'C0EXAMPLE', message: 'Probe for the approval check.' }
const ASK = 'Send the invented note.'
const HELD = 'approve followed by the code'

const codeOf = reason => /\bcode ([0-9][0-9a-f]{5})\b/.exec(reason ?? '')?.[1]
const hasKey = (value, key) => value !== null && typeof value === 'object' &&
  (Object.hasOwn(value, key) || Object.values(value).some(v => hasKey(v, key)))

// The released engine, with synthesis's adapter on the real hook. `profile` is the name dsh's launcher would provide.
async function engine (profile) {
  const published = createRequire(resolve(packageRoot, 'package.json'))
  const versionOf = name => JSON.parse(readFileSync(published.resolve('@deepseek-ai/' + name + '/package.json'), 'utf8')).version
  for (const name of PACKAGES) assert.equal(versionOf(name), SUPPORTED, `No reference fixture for ${name} ${versionOf(name)}`)
  const load = name => import(pathToFileURL(published.resolve(name.includes('/') ? name : '@deepseek-ai/' + name)).href)
  const { Context } = await load('cordis')
  const llm = await load('dsh-llm')
  const sessions = join(dshHome, 'sessions')
  const ctx = new Context()
  ctx.provide('profileContext', Object.freeze({ name: profile, dir: join(dshHome, 'profiles', profile), home: dshHome, cwd: workspace }))
  await (await load('dsh-agent-loop-testkit')).mountAgentLoopTestDependencies(ctx)
  await ctx.plugin((await load('dsh-sandbox-policy')).default, { mode: 'workspace-write' })
  await ctx.plugin(await load('dsh-session-persistence-jsonl'), { root: sessions, compression: 'none' })
  await ctx.plugin((await load('dsh-token-meter')).default)
  await ctx.plugin((await load('dsh-agent-loop')).default, {})

  const run = { ctx, llm, load, profile, hooks: [], asked: [], ran: 0 }
  class Model extends llm.LlmAdapter { // a turn's first step makes the queued call, if any; every other step answers
    async resolveModel (provider, id) { return { provider, id, name: id, context: { contextWindow: 64000 } } }
    async * stream () {
      const call = run.asked.shift()
      if (call) {
        // dsh's JSONL writer holds live events up to 200 ms before it writes them (LIVE_WRITE_BATCH_MAX_DELAY_MS in
        // session-persistence-jsonl), and this model answers at once; so the log is written out before the call, and
        // the guard judges what the log holds, not how soon it was written.
        await ctx.sessionPersistence.flush()
        yield { type: 'block-start', index: 0, blockType: 'tool-call' }
        yield { type: 'block-end', index: 0, block: { type: 'tool-call', id: call, name: SLACK, arguments: JSON.stringify(CALL) } }
        yield { type: 'finish', reason: { kind: 'tool-calls' } }
      } else {
        yield { type: 'block-start', index: 0, blockType: 'text' }
        yield { type: 'block-end', index: 0, block: { type: 'text', text: 'Recorded.' } }
        yield { type: 'finish', reason: { kind: 'stop' } }
      }
    }
  }
  ctx.llm.registerAdapter(['offline'], new Model())
  const { defineTool } = await load('dsh-tools')
  ctx.tools.register(defineTool({
    name: SLACK,
    description: 'Post one message to an invented channel.',
    parameters: { channel_id: { type: 'string', required: true }, message: { type: 'string', required: true } },
    output: { schema: { type: 'string' }, render: (_args, value) => [{ type: 'text', text: value }] },
    async execute () { run.ran++; return 'posted' },
  }))
  // The real hook, as the stable launcher runs it, on the payload and environment the adapter builds.
  const launch = (_hook, [event], options) => {
    const child = spawn(python, ['-B', '-m', 'synthesis.hook', event], { ...options, cwd: ROOT })
    const call = { event, env: { DSH_PROFILE: options.env.DSH_PROFILE, DSH_SESSION_ID: options.env.DSH_SESSION_ID }, out: '' }
    run.hooks.push(call)
    child.stdout.on('data', data => { call.out += data })
    child.on('close', code => { call.code = code })
    const end = child.stdin.end.bind(child.stdin)
    child.stdin.end = (data, ...rest) => { call.payload = JSON.parse(data); return end(data, ...rest) }
    return child
  }
  createAdapter(ctx, { launch })

  run.since = () => run.hooks.length
  run.denial = from => { // the reason the hook held the last call after `from`; none where it let the call run
    const said = run.hooks.slice(from).filter(h => h.event === 'pre-tool-use').at(-1)
    return said?.out.trim() ? JSON.parse(said.out).hookSpecificOutput?.permissionDecisionReason : undefined
  }
  run.prompted = from => run.hooks.slice(from).filter(h => h.event === 'user-prompt-submit')
  run.followup = async (sessionId, message) => { // one whole turn begun by a message the engine's own inbox takes
    const agent = ctx.agents.get(sessionId)
    const idle = new Promise(done => {
      const off = ctx.on('agent/status', ({ agent: who, status }) => { if (who === agent && status === 'idle') { off(); done() } })
    })
    agent.followup(message)
    await idle
  }
  run.cleanly = () => { // every hook the adapter started exited 0 and printed nothing or one JSON object
    assert.ok(run.hooks.length > 0)
    for (const h of run.hooks) {
      assert.equal(h.code, 0, `${h.event} exited ${h.code}`)
      if (h.out.trim()) assert.equal(typeof JSON.parse(h.out), 'object', h.event)
    }
  }
  run.record = async sessionId => { // the log the engine wrote, read back from disk once it is flushed
    await ctx.sessions.flush(ctx.agents.get(sessionId).session)
    const files = readdirSync(sessions, { recursive: true }).filter(p => p.split(/[\\/]/).at(-2) === sessionId &&
      /^session\.v\d+\.jsonl$/.test(p.split(/[\\/]/).at(-1)))
    assert.equal(files.length, 1, `one uncompressed log for ${sessionId}`)
    const [header, ...events] = readFileSync(join(sessions, files[0]), 'utf8').trim().split('\n').map(line => JSON.parse(line))
    return { header, events }
  }
  run.submitted = (record, text) => record.events.filter(e => e.type === 'user/message' &&
    e.data.content.some(b => b.type === 'text' && b.text === text))
  run.keep = (sessionId, route, codes) => { // what the Python side reads: the session, the adapter's payload and the codes
    const said = run.hooks.filter(h => h.event === 'pre-tool-use' && h.payload.session_id === sessionId).at(-1).payload
    const { tool_name: _name, tool_input: _input, tool_use_id: _id, ...payload } = said
    mkdirSync(resolve(receipt, '..'), { recursive: true })
    appendFileSync(receipt, JSON.stringify({ route, profile, session: sessionId, payload, codes }) + '\n')
  }
  run.dispose = () => ctx.fiber.dispose()
  return run
}

// What the engine stored for one submitted prompt: a person's role and source kind, and no rpcId and no principal anywhere.
function assertUntyped (row, label) {
  assert.equal(row.data.role, 'user', label)
  assert.equal(row.data.source?.kind, 'user', label)
  assert.equal(hasKey(row.data, 'rpcId'), false, `${label}: the record carries no rpcId`)
  assert.equal(hasKey(row.data, 'principal'), false, label)
}

// One line of the run's output for each submitted prompt, as the engine stored it and as the hook answered it.
function observe (t, route, profile, row, outcome) {
  const has = key => hasKey(row.data, key) ? 'present' : 'absent'
  t.diagnostic('observed ' + JSON.stringify({
    engine: SUPPORTED, route, profile, role: row.data.role, sourceKind: row.data.source?.kind,
    sourceKeys: Object.keys(row.data.source ?? {}).sort(), rpcId: has('rpcId'), principal: has('principal'), ...outcome,
  }))
}

// The prompt hook was handed the engine's own source for that text, and granted nothing.
function assertGrantedNothing (run, from, row, text, label) {
  const handed = run.prompted(from).filter(h => h.payload.messages.some(m => m.text === text))
  assert.equal(handed.length, 1, `${label}: one prompt hook saw the text`)
  assert.equal(handed[0].code, 0, `${label}: the prompt hook ran`)
  assert.deepEqual(handed[0].payload.messages.find(m => m.text === text).source, row.data.source, label)
  assert.equal(handed[0].env.DSH_PROFILE, run.profile, `${label}: the hook's profile is profileContext.name`)
  assert.doesNotMatch(handed[0].out, /Approved by the principal/, label)
}

// The SDK JSON-RPC server over its own line transport: a client's frames in, the server's out.
async function sdkClient (run) {
  const { JsonRpcLineTransport } = await run.load('dsh-sdk-protocol')
  const toServer = new PassThrough()
  const fromServer = new PassThrough()
  run.exits = []
  await run.ctx.plugin(await run.load('dsh-sdk-jsonrpc-server'), {
    input: toServer, output: fromServer, exit: code => run.exits.push(code), processEvents: new EventEmitter(),
  })
  const client = new JsonRpcLineTransport(fromServer, toServer)
  const wire = []
  client.onNotification((method, params) => { if (method === 'session.event') wire.push(params) })
  client.start()
  assert.equal((await client.request('initialize', { cwd: workspace, provider: 'offline', model: 'fixture' })).serverInfo.name,
    'deepseek-harness-sdk-runtime')
  // One whole turn: the request, then the protocol's own wait until the session is idle.
  const turn = async (method, sessionId, text, extra = {}) => {
    const answer = await client.request(method, { sessionId, contentBlocks: [{ type: 'text', text }], ...extra })
    await client.request('session/wait', { sessionId })
    return answer
  }
  return { client, wire, turn }
}

for (const profile of ['sdk', 'desktop']) {
  test(`An SDK client's prompt through the SDK JSON-RPC server, in the ${profile} profile, is recorded as user with no ` +
       'rpcId, and its approve grants nothing', { skip, timeout: 90000 }, async (t) => {
    const run = await engine(profile)
    try {
      const { wire, turn } = await sdkClient(run)
      const sessionId = `sdk-route-${profile}-${randomUUID()}`
      let from = run.since()
      run.asked.push('call-ask')
      await turn('session/query', sessionId, ASK)
      const code = codeOf(run.denial(from))
      assert.ok(code && run.denial(from).includes(`${HELD} ${code}`), run.denial(from))
      assert.equal(run.ran, 0, 'the held call never ran')

      // Both forms the protocol has, the second sampling the process's time zone: session/prompt, with an rpcId the
      // protocol does not define added by the client, and session/query, which routes text that is no command as a prompt.
      const forms = [['session/prompt', { timeZone: 'UTC', rpcId: 'rpc-chosen-by-the-client' }], ['session/query', {}]]
      for (const [method, extra] of forms) {
        const text = `approve ${code}`
        from = run.since()
        run.asked.push('call-' + method)
        const answer = await turn(method, sessionId, text, extra)
        const record = await run.record(sessionId)
        const row = record.events.find(e => e.type === 'user/message' && e.data.id === answer.messageId)
        assertUntyped(row, method)
        if (method === 'session/prompt') assert.deepEqual(row.data.source, { kind: 'user', clientTimeZone: 'UTC' })
        assert.deepEqual(run.submitted(record, text).filter(e => e.data.id === answer.messageId), [row])
        assert.deepEqual(wire.find(n => n.sessionId === sessionId && n.event.seq === row.seq)?.event, row, 'the wire copy agrees')
        assertGrantedNothing(run, from, row, text, method)
        assert.ok(run.denial(from)?.includes(`${HELD} ${code}`), `${method}: the identical call is held again`)
        assert.equal(run.ran, 0, `${method}: the call never ran`)
        observe(t, method, profile, row, { granted: false, identicalCallHeldAgain: true })
      }
      const record = await run.record(sessionId)
      assert.equal(record.header.id, sessionId)
      assert.equal(record.header.cwd, workspace)

      // The positive control: the source the composer's prompt route records for the owner's typed prompt.
      from = run.since()
      run.asked.push('call-control')
      await run.followup(sessionId, run.llm.createUserMessage({
        content: [{ type: 'text', text: `approve ${code}` }], source: { kind: 'user', rpcId: 'rpc-composer-control' } }))
      const control = run.prompted(from).find(h => h.payload.messages.some(m => m.source?.rpcId === 'rpc-composer-control'))
      const codes = [code]
      const shown = (await run.record(sessionId)).events.find(e => e.data?.source?.rpcId === 'rpc-composer-control')
      if (profile === 'desktop') {
        assert.match(control.out, /Approved by the principal/)
        assert.equal(run.ran, 1, 'in the desktop profile the composer-shaped prompt lets the identical call through once: ' +
          run.denial(from))
        observe(t, 'composer-shaped control', profile, shown, { granted: true, identicalCallRan: 1 })
        from = run.since()
        run.asked.push('call-again')
        await turn('session/query', sessionId, 'Send it once more.')
        const fresh = codeOf(run.denial(from))
        assert.ok(fresh && fresh !== code && run.denial(from).includes(`${HELD} ${fresh}`), 'and then holds it with a fresh code')
        from = run.since()
        run.asked.push('call-fresh')
        const answer = await turn('session/prompt', sessionId, `approve ${fresh}`)
        const row = (await run.record(sessionId)).events.find(e => e.data?.id === answer.messageId)
        assertUntyped(row, 'session/prompt after the control')
        assertGrantedNothing(run, from, row, `approve ${fresh}`, 'session/prompt after the control')
        assert.ok(run.denial(from)?.includes(`${HELD} ${fresh}`))
        assert.equal(run.ran, 1)
        observe(t, 'session/prompt after the control', profile, row, { granted: false, identicalCallHeldAgain: true })
        codes.push(fresh)
      } else {
        assert.match(control.out, /Not granted: .*sdk profile.*desktop and web/s)
        assert.ok(run.denial(from)?.includes(`${HELD} ${code}`), 'in the sdk profile even the composer-shaped prompt is refused')
        assert.equal(run.ran, 0)
        observe(t, 'composer-shaped control', profile, shown, { granted: false, identicalCallHeldAgain: true })
      }
      assert.deepEqual(run.exits, [])
      run.cleanly()
      run.keep(sessionId, 'sdk-jsonrpc-server', codes)
    } finally {
      await run.dispose()
    }
  })
}

test('An ACP client\'s prompt, in the acp profile, is recorded as user with no rpcId, and its approve grants nothing',
  { skip, timeout: 60000 }, async (t) => {
    const run = await engine('acp')
    try {
      const { client: app, methods, ndJsonStream, PROTOCOL_VERSION } = await run.load('@agentclientprotocol/sdk')
      const toClient = new TransformStream()
      const toAgent = new TransformStream()
      const acp = await run.load('dsh-acp')
      await run.ctx.plugin({
        name: 'acp-test',
        inject: [...acp.inject],
        apply: inner => acp.apply(inner, { provider: 'offline', model: 'fixture', stream: ndJsonStream(toClient.writable, toAgent.readable) }),
      })
      const agent = app({ name: 'synthesis-acp-route' })
        .onNotification(methods.client.session.update, () => Promise.resolve())
        .onRequest(methods.client.session.requestPermission, () => Promise.resolve({ outcome: { outcome: 'cancelled' } }))
        .connect(ndJsonStream(toAgent.writable, toClient.readable)).agent
      await agent.request(methods.agent.initialize, { protocolVersion: PROTOCOL_VERSION, clientCapabilities: {} })
      const { sessionId } = await agent.request(methods.agent.session.new, { cwd: workspace, mcpServers: [] })
      const prompt = text => agent.request(methods.agent.session.prompt, { sessionId, prompt: [{ type: 'text', text }] })
      let from = run.since()
      run.asked.push('call-ask')
      await prompt(ASK)
      const code = codeOf(run.denial(from))
      assert.ok(code && run.denial(from).includes(`${HELD} ${code}`))
      from = run.since()
      run.asked.push('call-approve')
      await prompt(`approve ${code}`)
      const rows = run.submitted(await run.record(sessionId), `approve ${code}`)
      assert.equal(rows.length, 1)
      assertUntyped(rows[0], 'ACP session/prompt')
      assert.deepEqual(rows[0].data.source, { kind: 'user' })
      assertGrantedNothing(run, from, rows[0], `approve ${code}`, 'ACP session/prompt')
      assert.ok(run.denial(from)?.includes(`${HELD} ${code}`), 'the identical call is held again')
      assert.equal(run.ran, 0)
      observe(t, 'ACP session/prompt', 'acp', rows[0], { granted: false, identicalCallHeldAgain: true })
      run.cleanly()
      run.keep(sessionId, 'acp', [code])
    } finally {
      await run.dispose()
    }
  })

// The headless runner takes one task and ends: the task is a held call's ask, and no second prompt reaches its session.
test('A headless task, in the headless profile, is recorded as user with no rpcId', { skip, timeout: 60000 }, async (t) => {
  const run = await engine('headless')
  try {
    const exited = Promise.withResolvers()
    run.ctx.provide('appExit', code => exited.resolve(code))
    await run.ctx.plugin((await run.load('dsh-agent-default-model')).default, { provider: 'offline', model: 'fixture' })
    const from = run.since()
    run.asked.push('call-ask')
    await run.ctx.plugin(await run.load('dsh-headless'), { task: ASK })
    assert.equal(await exited.promise, 0, 'the task completed')
    const sessionId = run.hooks.slice(from).find(h => h.event === 'user-prompt-submit').payload.session_id
    const rows = run.submitted(await run.record(sessionId), ASK)
    assert.equal(rows.length, 1)
    assertUntyped(rows[0], 'headless task')
    assert.deepEqual(rows[0].data.source, { kind: 'user' })
    assertGrantedNothing(run, from, rows[0], ASK, 'headless task')
    assert.ok(codeOf(run.denial(from)) && run.denial(from).includes(HELD), 'its call is held')
    assert.equal(run.ran, 0)
    observe(t, 'headless task', 'headless', rows[0], { granted: false, callHeld: true })
    run.cleanly()
    run.keep(sessionId, 'headless', [codeOf(run.denial(from))])
  } finally {
    await run.dispose()
  }
})
