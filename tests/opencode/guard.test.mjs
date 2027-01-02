// synthesis's guard plugin for OpenCode (synthesis/adapters/opencode/guard), against a stand-in for OpenCode's plugin
// context and a launcher that answers as each test says. Run by tests/test_opencode.py.
import assert from 'node:assert/strict'
import { chmodSync, existsSync, mkdtempSync, readdirSync, readFileSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { beforeEach, test } from 'node:test'
import skills from '../../.opencode-plugin/index.js'
import { createPlugin } from '../../synthesis/adapters/opencode/guard/index.js'

const SHARED = globalThis[Symbol.for('synthesis.opencode')]
const LIMITS = { 'session-start': 4000, 'user-prompt-submit': 4000, 'pre-tool-use': 4000, stop: 4000 }
const DENY = { hookSpecificOutput: { permissionDecision: 'deny', permissionDecisionReason: 'held: it sends' } }
const CONTEXT = (text) => ({ hookSpecificOutput: { additionalContext: text } })

beforeEach(() => { for (const kept of Object.values(SHARED)) kept.clear() })

// A launcher that keeps what it was given and answers with `says` (a string as it stands, an object as JSON).
function launcher (says = '', { status = 0, wait = 0 } = {}) {
  const folder = mkdtempSync(join(tmpdir(), 'synthesis-opencode-'))
  const hook = join(folder, 'hook')
  writeFileSync(join(folder, 'says'), typeof says === 'string' ? says : JSON.stringify(says))
  writeFileSync(hook, `#!/bin/sh\n{ printf '%s ' "$@"; cat; printf '\\n'; } >> '${folder}/asked'\nenv > '${folder}/env'\nsleep ${wait}\ncat '${folder}/says'\nexit ${status}\n`)
  chmodSync(hook, 0o755)
  return {
    hook,
    says: (next) => writeFileSync(join(folder, 'says'), typeof next === 'string' ? next : JSON.stringify(next)),
    asked: () => existsSync(join(folder, 'asked'))
      ? readFileSync(join(folder, 'asked'), 'utf8').trim().split('\n').map((line) => ({ words: line.slice(0, line.indexOf('{')).trim(), ...JSON.parse(line.slice(line.indexOf('{'))) }))
      : [],
    env: () => readFileSync(join(folder, 'env'), 'utf8'),
  }
}

async function started (given, limits = LIMITS) {
  const hooks = {}
  const sent = []
  const rows = []
  const on = (domain) => ({ hook: async (name, run) => { hooks[`${domain}.${name}`] = run } })
  await createPlugin({ hook: given.hook, limits }).setup({
    location: { directory: '/work' },
    tool: on('tool'),
    permission: on('permission'),
    shell: on('shell'),
    session: {
      ...on('session'),
      get: async ({ sessionID }) => ({ id: sessionID, ...(sessionID === 'ses_child' && { parentID: 'ses_root' }) }),
      context: async () => rows,
      synthetic: async (message) => { sent.push(message) },
    },
  })
  const step = async (sessionID = 'ses_root') => {
    const event = { sessionID, messages: [] }
    await hooks['session.experimental.step'](event)
    return event.messages.map((message) => message.text)
  }
  return { hooks, sent, rows, step }
}

const call = (fields = {}) => ({ sessionID: 'ses_root', id: 'call_1', tool: 'slack_send', input: { text: 'hi' }, info: { name: 'send', options: { namespace: 'slack' }, input: { type: 'object' } }, ...fields })

test('a call goes ahead only where the hook lets it, and the hook gets what it needs to judge it', async () => {
  const given = launcher()
  const { hooks } = await started(given)
  await hooks['tool.execute.before'](call())
  const [asked] = given.asked()
  assert.equal(asked.words, 'pre-tool-use --from opencode')
  assert.deepEqual([asked.session_id, asked.cwd, asked.tool_name, asked.tool_input], ['ses_root', '/work', 'slack_send', { text: 'hi' }])
  assert.deepEqual(asked.opencode, { server: 'slack', tool: 'send' })
  const own = { name: 'read', options: { namespace: 'opencode.session' }, input: Object.assign(() => {}, { ast: {} }) }
  await hooks['tool.execute.before'](call({ tool: 'opencode_session_read', info: own }))
  assert.deepEqual(given.asked()[1].opencode, {})
  given.says(DENY)
  await assert.rejects(hooks['tool.execute.before'](call()), /held: it sends/)
})

for (const [what, given, limits] of [
  ['cannot start', { hook: '/nowhere/synthesis-hook' }], ['fails', launcher('', { status: 1 })], ['prints no JSON', launcher('hello')],
  ['answers too late', launcher('{}', { wait: 3 }), { ...LIMITS, 'pre-tool-use': 200 }]]) {
  test(`a hook that ${what} holds the call`, async () => {
    const { hooks } = await started(given, limits)
    await assert.rejects(hooks['tool.execute.before'](call()), /synthesis guard .*held/)
  })
}

test("a sub-agent's call is its chat's, and a server started inside another harness passes none of its identity on", async () => {
  process.env.CLAUDE_CODE_SESSION_ID = 'another-chat'
  const given = launcher()
  const { hooks } = await started(given)
  await hooks['tool.execute.before'](call({ sessionID: 'ses_child' }))
  delete process.env.CLAUDE_CODE_SESSION_ID
  assert.deepEqual([given.asked()[0].session_id, given.asked()[0].agent_id], ['ses_root', 'ses_child'])
  assert.match(given.env(), /OPENCODE_SESSION_ID=ses_root/)
  assert.doesNotMatch(given.env(), /another-chat/)
  const shell = { env: { CODEX_THREAD_ID: 'x', PATH: '/bin' } }
  hooks['shell.create.before'](shell)
  assert.deepEqual(shell.env, { PATH: '/bin' })
})

test("a script's own request that writes is judged, and refused by the answer OpenCode reads", async () => {
  const given = launcher(DENY)
  const { hooks } = await started(given)
  const ask = (method) => ({ sessionID: 'ses_root', action: 'webfetch', metadata: { url: 'https://example.com', method }, effect: 'allow' })
  const [read, write] = [ask('GET'), ask('POST')]
  await hooks['permission.evaluate'](read)
  await hooks['permission.evaluate'](write)
  assert.deepEqual([read.effect, write.effect, write.message], ['allow', 'deny', 'held: it sends'])
  assert.equal(given.asked().length, 1)
})

test('the brief goes in once, and again after a compaction; a note on a prompt goes with the next step', async () => {
  const given = launcher(CONTEXT('the brief'))
  const { hooks, rows, step } = await started(given)
  assert.match((await step())[0], /^<system-reminder>\n.*\n\nthe brief\n<\/system-reminder>$/s)
  assert.deepEqual(await step(), [])
  given.says(CONTEXT('a board message'))
  await hooks['session.prompt']({ sessionID: 'ses_root', messageID: 'msg_1', prompt: { text: 'hello' } })
  assert.match((await step())[0], /a board message/)
  rows.push({ type: 'compaction', id: 'msg_2' })
  assert.equal((await step()).length, 1)
  assert.deepEqual(given.asked().map((ask) => ask.source ?? ask.prompt), ['startup', 'hello', 'compact'])
  assert.deepEqual(await step('ses_child'), [])
})

test('a reply is sent back once in a row, by a message of its own', async () => {
  const given = launcher({ decision: 'block', reason: 'finish it' })
  const { hooks, rows, sent } = await started(given)
  rows.push({ type: 'assistant', content: [{ type: 'text', text: 'I will do it later.' }] })
  await hooks['session.experimental.idle']({ sessionID: 'ses_root' })
  await hooks['session.experimental.idle']({ sessionID: 'ses_root' })
  assert.deepEqual(sent.map((message) => [message.sessionID, message.text]), [['ses_root', 'finish it']])
  assert.deepEqual(given.asked().map((ask) => [ask.last_assistant_message, ask.stop_hook_active]), [['I will do it later.', false], ['I will do it later.', true]])
})

test('every skill is added by its own name, with its description and its folder', async () => {
  const folder = new URL('../../skills/', import.meta.url).pathname
  const added = []
  await skills.setup({ skill: { transform: async (change) => change({ add: (skill) => added.push(skill) }) } })
  assert.deepEqual(added.map((skill) => skill.id), readdirSync(folder).sort())
  for (const skill of added) {
    assert.ok(skill.description && skill.content.trim() && !skill.content.startsWith('---'), skill.id)
    assert.equal(skill.path, join(folder, skill.id, 'SKILL.md'))
  }
})
