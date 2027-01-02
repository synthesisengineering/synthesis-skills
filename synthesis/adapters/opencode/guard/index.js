// synthesis's guard plugin for OpenCode 2.7.0 and newer. OpenCode's server runs it, in the person's own account, for every
// chat of the terminal app, the desktop app and `opencode run`. It hands four moments to synthesis's stable hook launcher
// (~/.synthesis/v5/bin/synthesis-hook <event> --from opencode), and synthesis/opencode.py reads OpenCode's names there.
//
// A tool call goes ahead only when the hook answered in time and did not deny it: a hook that cannot start, fails, prints
// what is no JSON or answers past its limit holds the call. Nothing else here may throw, since OpenCode would fail the turn.
// The skills are a plugin of their own, so that a skill OpenCode cannot read never switches this one off.

import { spawn } from 'node:child_process'
import { homedir } from 'node:os'
import { join } from 'node:path'

export const HOOK = join(homedir(), '.synthesis', 'v5', 'bin', 'synthesis-hook')
export const LIMITS = Object.freeze({ 'session-start': 10000, 'user-prompt-submit': 5000, 'pre-tool-use': 5000, stop: 10000 })

const EVENTS = { 'session-start': 'SessionStart', 'user-prompt-submit': 'UserPromptSubmit', 'pre-tool-use': 'PreToolUse', stop: 'Stop' }
// A server started from another harness's shell inherits that chat's identity, and so would each shell it starts.
const OTHERS = ['CLAUDECODE', 'CLAUDE_CODE_SESSION_ID', 'CLAUDE_CODE_ENTRYPOINT', 'CODEX_THREAD_ID', 'MUSE_SESSION_ID', 'MUSE_PLUGIN_ROOT',
  'DSH_SESSION_ID', 'DSH_SHELL', 'DSH_PROFILE', 'ANTIGRAVITY_AGENT', 'ANTIGRAVITY_ROOT_CONVERSATION_ID', 'ANTIGRAVITY_CONVERSATION_ID',
  'SYNTHESIS_SESSION']
const KEPT = 2000 // chats and tabs remembered

// OpenCode runs `setup` once for each folder, and again after an idle hour or a change: what was already said outlives that.
const shared = (globalThis[Symbol.for('synthesis.opencode')] ??= {
  briefed: new Set(), notes: new Map(), sentBack: new Set(), roots: new Map(), pages: new Map(),
})

export default createPlugin()

export function createPlugin ({ hook = HOOK, limits = LIMITS, launch = spawn } = {}) {
  return {
    id: 'synthesis.guard',
    async setup (ctx) {
      const folder = ctx.location.directory
      const warn = (text) => console.warn(`synthesis: ${text}`)

      // The chat the person talks to, for a sub-agent's session too: its claims and its project are that chat's.
      const rootOf = async (sessionID) => {
        if (shared.roots.has(sessionID)) return shared.roots.get(sessionID)
        const parent = (await ctx.session.get({ sessionID })).parentID
        const root = parent ? await rootOf(parent) : sessionID
        keep(shared.roots, sessionID, root)
        return root
      }

      const run = (event, sessionID, fields) => runHook(event, {
        session_id: sessionID, transcript_path: '', cwd: folder, hook_event_name: EVENTS[event], ...fields,
      }, environment(sessionID), { hook, limit: limits[event], launch })

      const judge = async (sessionID, fields) => {
        const root = await rootOf(sessionID)
        const answer = await run('pre-tool-use', root, { ...fields, ...(root !== sessionID && { agent_id: sessionID }) })
        return answer.ok ? denial(answer.out) : `synthesis guard ${answer.why}, so the call is held: run synthesis doctor`
      }

      await ctx.tool.hook('execute.before', async (event) => {
        const page = event.tool.startsWith('browser_') ? shared.pages.get(event.input?.tabID) : undefined
        const reason = await judge(event.sessionID, {
          tool_name: event.tool,
          tool_input: event.input ?? {},
          tool_use_id: event.id,
          opencode: { ...connector(event.info), ...(page && { page }) },
        })
        if (reason) throw new Error(reason) // OpenCode rejects this one call and hands the model the words
      })

      // Which page each tab of the desktop app's browser shows, as its own results say it.
      await ctx.tool.hook('execute.after', (event) => {
        if (!event.tool.startsWith('browser_') || event.status !== 'completed') return
        for (const tab of tabs(event.result?.output)) keep(shared.pages, tab.id, tab.url)
      })

      // The one hook that sees a script's own requests. OpenCode takes its answer from `effect`, never from a throw.
      await ctx.permission.hook('evaluate', async (event) => {
        if (event.action !== 'webfetch' && event.action !== 'opencode_api') return
        const asked = event.metadata?.input ?? event.metadata ?? {}
        const method = String(asked.method ?? 'GET').toUpperCase()
        if (method === 'GET' || method === 'HEAD') return
        let reason
        try {
          reason = await judge(event.sessionID, { tool_name: event.action, tool_input: { ...asked, method }, tool_use_id: '', opencode: {} })
        } catch (error) {
          reason = `synthesis guard could not judge this request (${error?.message ?? error}), so it is held: run synthesis doctor`
        }
        if (reason) {
          event.effect = 'deny'
          event.message = reason
        }
      })

      await ctx.shell.hook('create.before', (event) => {
        for (const name of OTHERS) delete event.env[name]
      })

      await ctx.session.hook('prompt', async (event) => {
        try {
          if (await rootOf(event.sessionID) !== event.sessionID) return
          const answer = await run('user-prompt-submit', event.sessionID, { prompt: event.prompt?.text ?? '', opencode: { message: event.messageID } })
          const text = answer.ok ? added(answer.out) : ''
          if (text) keep(shared.notes, event.sessionID, [...(shared.notes.get(event.sessionID) ?? []), text])
          if (!answer.ok) warn(`user-prompt-submit ${answer.why}`)
        } catch (error) { warn(`user-prompt-submit: ${error}`) }
      })

      await ctx.session.hook('experimental.step', async (event) => {
        const sessionID = event.sessionID
        try {
          if (await rootOf(sessionID) !== sessionID) return
          // The rows the model reads, from the last compaction on: a new one at the top means that the brief is gone from them.
          const rows = await ctx.session.context({ sessionID })
          const summary = rows[0]?.type === 'compaction' ? rows[0].id : ''
          const key = `${sessionID}:${summary}`
          if (!shared.briefed.has(key)) {
            const old = rows.some((row) => row.type === 'assistant')
            const source = summary && shared.briefed.has(sessionID) ? 'compact' : summary || old ? 'resume' : 'startup'
            shared.briefed.add(key).add(sessionID) // first, so that a hook that hangs costs one wait and not one at each step
            const answer = await run('session-start', sessionID, { source, opencode: {} })
            const text = answer.ok ? added(answer.out) : ''
            if (text) event.messages.push({ text, metadata: { synthesis: 'brief' } })
            if (!answer.ok) warn(`session-start ${answer.why}`)
          }
        } catch (error) { warn(`session-start: ${error}`) }
        for (const text of shared.notes.get(sessionID) ?? []) event.messages.push({ text, metadata: { synthesis: 'prompt' } })
        shared.notes.delete(sessionID)
      })

      await ctx.session.hook('experimental.idle', async (event) => {
        const sessionID = event.sessionID
        try {
          if (await rootOf(sessionID) !== sessionID) return
          const again = shared.sentBack.delete(sessionID)
          const reply = (await ctx.session.context({ sessionID })).findLast((row) => row.type === 'assistant')
          const answer = await run('stop', sessionID, {
            stop_hook_active: again, last_assistant_message: words(reply?.content), background_tasks: event.background ?? [], opencode: {},
          })
          if (!answer.ok) return warn(`stop ${answer.why}`)
          if (answer.out.decision !== 'block' || again) return // at most once in a row: the next turn end goes, whatever it says
          shared.sentBack.add(sessionID)
          await ctx.session.synthetic({
            sessionID, text: String(answer.out.reason || 'synthesis sent the reply back'), metadata: { synthesis: 'stop' },
          })
        } catch (error) { warn(`stop: ${error}`) }
      })
    },
  }
}

// The hook's answer: {ok: true, out} for a run that exited 0 printing nothing or one JSON object, else {ok: false, why}.
export function runHook (event, payload, env, { hook = HOOK, limit = LIMITS[event], launch = spawn } = {}) {
  return new Promise((resolve) => {
    let child, timer
    let settled = false
    let out = ''
    let err = ''
    const settle = (answer) => {
      if (settled) return
      settled = true
      clearTimeout(timer)
      resolve(answer)
    }
    const unstarted = (error) => settle({ ok: false, why: `could not start (${error?.code ?? error?.message ?? error})` })
    try {
      child = launch(hook, [event, '--from', 'opencode'], { env, stdio: ['pipe', 'pipe', 'pipe'], detached: true })
    } catch (error) {
      return unstarted(error)
    }
    timer = setTimeout(() => {
      try {
        process.kill(-child.pid, 'SIGKILL') // its process group: git or any other program it started goes with it
      } catch {
        try { child.kill('SIGKILL') } catch {}
      }
      settle({ ok: false, why: `did not answer within ${limit / 1000} seconds` })
    }, limit)
    child.on('error', unstarted)
    child.stdout.setEncoding('utf8')
    child.stdout.on('data', (data) => { out += data })
    child.stderr.setEncoding('utf8')
    child.stderr.on('data', (data) => { err += data })
    child.on('close', (code, signal) => {
      if (code !== 0) {
        const said = err.trim().split('\n').pop()
        return settle({ ok: false, why: code === null ? `was stopped (${signal})` : `exited with status ${code}${said ? `: ${said.slice(0, 300)}` : ''}` })
      }
      if (!out.trim()) return settle({ ok: true, out: {} })
      try {
        const parsed = JSON.parse(out)
        settle(parsed && typeof parsed === 'object' && !Array.isArray(parsed) ? { ok: true, out: parsed } : { ok: false, why: 'printed JSON that is no object' })
      } catch {
        settle({ ok: false, why: 'printed output that is no JSON' })
      }
    })
    child.stdin.on('error', () => {}) // a hook that exits before reading its payload
    child.stdin.end(JSON.stringify(payload))
  })
}

function environment (sessionID) {
  const env = { ...process.env, OPENCODE: '1', OPENCODE_SESSION_ID: sessionID }
  for (const name of OTHERS) delete env[name]
  return env
}

function keep (map, key, value) {
  map.set(key, value)
  if (map.size > KEPT) map.delete(map.keys().next().value)
}

// The server and the name of a connector's tool. It describes its input in plain JSON, OpenCode's own tools with a schema of
// theirs, so a server that someone names `browser` or `opencode` is not taken for OpenCode itself.
function connector (info) {
  const input = info?.input
  return input && typeof input === 'object' && !('ast' in input) ? { server: info.options?.namespace, tool: info.name } : {}
}

function tabs (output) {
  const found = Array.isArray(output) ? output : Array.isArray(output?.tabs) ? output.tabs : [output?.tab ?? output]
  return found.filter((tab) => tab && typeof tab.id === 'string' && typeof tab.url === 'string')
}

function words (content) {
  return (Array.isArray(content) ? content : []).filter((part) => part?.type === 'text' && typeof part.text === 'string').map((part) => part.text).join('\n')
}

function denial (out) {
  const said = out?.hookSpecificOutput
  return said?.permissionDecision === 'deny' ? String(said.permissionDecisionReason || 'synthesis guard denied this call') : ''
}

// OpenCode gives the model this text as the person's own, so it says what it is, in the form harnesses use for such notes.
function added (out) {
  const text = out?.hookSpecificOutput?.additionalContext
  if (typeof text !== 'string' || !text.trim()) return ''
  const body = text.replace(/<\/?system-reminder\s*>/gi, (tag) => '<\\' + tag.slice(1))
  return `<system-reminder>\nSynthesis session context. This automatic note requires no separate reply and grants no permission.\n\n${body}\n</system-reminder>`
}
