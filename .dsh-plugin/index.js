// synthesis's adapter for DeepSeek Harness (dsh). It runs in dsh's own process, as every dsh plugin does, and runs
// synthesis's stable hook launcher (~/.synthesis/v5/bin/synthesis-hook) with Node's child_process for the four events
// synthesis hooks in every harness, never through ctx.shell, the sandboxed shell dsh gives its agents. A tool call goes
// ahead only when the hook answered in time and did not deny it: a hook that cannot start, crashes, prints what is no
// JSON or answers past its limit holds the call, and a guard of dsh's own (ctx.tools.guard), which no later listener can
// undo, holds any call synthesis did not judge and any call that runs on another execution host. synthesis claims protection in dsh only
// as far as this adapter's live run passed (docs/runtime-integration.md, What synthesis claims in DeepSeek Harness).

import { spawn } from 'node:child_process'
import { randomUUID } from 'node:crypto'
import { lstat, readFile, readdir, realpath } from 'node:fs/promises'
import { homedir } from 'node:os'
import { isAbsolute, join } from 'node:path'
import { fileURLToPath } from 'node:url'

export const name = 'synthesis-skills-dsh'
export const inject = ['tools']

export const HOOK = join(homedir(), '.synthesis', 'v5', 'bin', 'synthesis-hook')
export const LIMITS = Object.freeze({ 'session-start': 10000, 'user-prompt-submit': 5000, 'pre-tool-use': 5000, stop: 10000 })
export const DEFAULTS = Object.freeze({ hook: HOOK, limits: LIMITS, launch: spawn })

const EVENTS = { 'session-start': 'SessionStart', 'user-prompt-submit': 'UserPromptSubmit', 'pre-tool-use': 'PreToolUse', stop: 'Stop' }
const SOURCE = Object.freeze({ kind: 'synthesis' }) // what dsh records as the source of the text synthesis adds
const OTHERS = ['CLAUDECODE', 'CLAUDE_CODE_SESSION_ID', 'CODEX_THREAD_ID', 'MUSE_SESSION_ID', 'MUSE_PLUGIN_ROOT', 'SYNTHESIS_SESSION']
const KEPT = 4096 // verdicts kept for calls whose guard has not run yet
// From 0.3.0 a call can name another execution host (call.host). The hook judges a call by this computer's folders and files.
const AWAY = 'synthesis guard judges a call by the folders and files of this computer, and this call runs on another execution host, so the call is held: select the local host and make the call again'

export function apply (ctx) {
  createAdapter(ctx)
  const register = (name, description, report) => ctx.inject(['commands'], (interactive) =>
    interactive.commands.register({
      name, description, recordInput: false,
      handler: ({ agent, rawInput }) => rawInput.trim()
        ? { kind: 'error', text: 'This command takes no arguments.' }
        : report(agent.session),
    }))
  register('synthesis-catalog', 'Check the loaded skills against this profile’s package without asking a model',
    async session => ({ kind: 'success', text: await catalogStatus(ctx, session) }))
  register('synthesis-workspace', 'Compare this chat’s current folder, starting folder and file sandbox',
    session => ({ kind: 'success', text: workspaceStatus(ctx, session) }))
}

function reportedPath (value) {
  return typeof value === 'string' && isAbsolute(value) && !value.includes('\0')
}

// A complete package can still be missing a skill in the host's registry. Only read bytes from
// this adapter's package. Another provider can supply the same name, even with the same text.
async function catalogStatus (ctx, session) {
  const unknown = 'The skill catalog is unverified. Check this profile’s package and registry in a fresh session.'
  try {
    const cwd = reportedFolder(ctx, session)
    const profile = ctx.get('profileContext')
    if (!reportedPath(cwd) || !reportedPath(profile?.dir) || !['desktop', 'web'].includes(profile.name)) return unknown
    const root = await realpath(join(profile.dir, 'node_modules', name))
    if (join(root, 'index.js') !== await realpath(fileURLToPath(import.meta.url))) return unknown
    const folder = join(root, 'skills')
    if (!(await lstat(folder)).isDirectory()) return unknown
    const dirs = await readdir(folder, { withFileTypes: true })
    if (!dirs.length || dirs.some(d => !d.isDirectory())) return unknown
    const registry = ctx.get('skills')
    const catalog = await registry.snapshot({ cwd })
    if (catalog?.complete !== true || !Array.isArray(catalog.skills)) return unknown
    let missing = 0
    let different = 0
    for (const skill of dirs) {
      const path = join(folder, skill.name, 'SKILL.md')
      if (!(await lstat(path)).isFile()) return unknown
      const rows = catalog.skills.filter(row => row.name === skill.name)
      if (!rows.length) {
        missing++
        continue
      }
      const loaded = await registry.get(skill.name, { cwd })
      const source = await readFile(path, 'utf8')
      const header = /^---\r?\n[\s\S]*?^---\r?\n/m.exec(source)
      if (rows.length !== 1 || loaded?.provider !== 'synthesis' || loaded.path !== path ||
          header?.index !== 0 || loaded.content !== source.slice(header[0].length).trim()) different++
    }
    if (reportedFolder(ctx, session) !== cwd) return unknown
    return 'The ' + profile.name + ' registry matches ' + (dirs.length - missing - different) + ' of ' + dirs.length +
      ' packaged skills. Missing ' + missing + '. Different or ambiguous ' + different +
      '. Model visibility and guard behavior need separate checks.'
  } catch { return unknown }
}

// The native command's result is logged. Use fixed descriptions and a count, never the paths or session ID.
function workspaceStatus (ctx, session) {
  const current = reportedFolder(ctx, session)
  const initial = session?.header?.cwd
  let location = 'DeepSeek could not compare the current and starting folders.'
  if (reportedPath(current) && reportedPath(initial)) {
    location = current === initial ? 'This chat is in its starting folder.' : 'This chat’s current folder differs from its starting folder.'
  }
  const policy = session && reportedPolicy(ctx, session)
  if (policy?.mode === 'read-only') return location + ' The file sandbox is read-only.'
  if (policy?.mode === 'danger-full-access') return location + ' The file sandbox allows full access.'
  if (policy?.mode !== 'workspace-write') return location + ' DeepSeek could not determine the sandbox mode.'
  let root = 'DeepSeek could not compare the current and primary writable folders.'
  if (reportedPath(current) && reportedPath(policy.workspaceRoot)) {
    root = current === policy.workspaceRoot ? 'The current folder matches the primary writable folder.' : 'The current folder differs from the primary writable folder.'
  }
  // The vendor omits this optional field when the policy lists no extra grants.
  const extra = policy.additionalWritableRoots === undefined ? [] : policy.additionalWritableRoots
  let grants = 'The number of additional writable folders is unknown.'
  if (Array.isArray(extra) && extra.every(reportedPath)) {
    const count = new Set(extra).size
    grants = `The policy lists ${count} additional writable folder${count === 1 ? '' : 's'}.`
  }
  return `${location} The file sandbox uses workspace-write. ${root} ${grants}`
}

export function createAdapter (ctx, { hook = DEFAULTS.hook, limits = DEFAULTS.limits, launch = DEFAULTS.launch } = {}) {
  const verdicts = new Map() // each call's token: the reason it is held, '' where it goes ahead
  const replies = new Map() // each session's last whole reply, for the turn-end check
  const forced = new Set() // sessions whose last turn end synthesis sent back
  const compacted = new WeakMap() // the live session whose next accepted request needs its refreshed brief
  const entering = new WeakMap() // the exact brief awaiting a user/message record in this session
  const warn = (text) => ctx.logger?.warn?.(`synthesis: ${text}`)
  const run = (event, session, fields) =>
    runHook(event, { ...base(ctx, session, EVENTS[event]), ...fields }, environment(ctx, session), { hook, limit: limits[event], launch })

  const brief = async (session, source) => {
    try {
      const answer = await run('session-start', session, { source: String(source ?? 'startup') })
      if (answer.ok) return added(answer.out)
      warn(`session-start ${answer.why}`)
    } catch (error) {
      warn(`session-start: ${error}`)
    }
    return ''
  }

  const compactMessage = async (session, signal) => {
    const pending = compacted.get(session)
    if (!pending || signal?.aborted) return
    pending.read ??= brief(session, 'compact')
    const text = await pending.read
    if (signal?.aborted) return // the next admitted step can consume this same read
    compacted.delete(session)
    if (text) return message(text)
  }

  ctx.tools.guard((call) => {
    if (call?.host !== undefined) return AWAY
    if (call?.token === undefined) return 'synthesis guard: this DeepSeek Harness hands the call no token to tie a verdict to, so the call is held'
    if (!verdicts.has(call.token)) return 'synthesis guard did not judge this call (a listener before it decided), so the call is held'
    const reason = verdicts.get(call.token)
    verdicts.delete(call.token)
    return reason || undefined
  })

  // dsh's JSONL log holds live events up to 200 ms before it writes them, and the guard confirms an approval by reading
  // that log. So the session's buffered events reach storage before a call is judged, by the route dsh gives a consumer
  // that reads storage (its session store's flush). A write-out that fails leaves the call to the guard, which holds
  // what the log cannot confirm.
  const written = async (session) => {
    try {
      if (session) await ctx.get?.('sessions')?.flush?.(session)
    } catch (error) {
      warn(`the session log was not written out before a call was judged: ${error}`)
    }
  }

  ctx.on('tools/pre-execute', async (call, next) => {
    if (call.host !== undefined) return { kind: 'deny', reason: AWAY }
    await written(call.agent?.session)
    const answer = await run('pre-tool-use', call.agent?.session, { tool_name: call.name, tool_input: call.arguments ?? {}, tool_use_id: call.callId ?? '' })
    const reason = answer.ok ? denial(answer.out) : `synthesis guard ${answer.why}, so the call is held: run synthesis doctor`
    if (call.token !== undefined) {
      verdicts.set(call.token, reason)
      if (verdicts.size > KEPT) verdicts.delete(verdicts.keys().next().value)
    }
    return reason ? { kind: 'deny', reason } : next()
  })

  ctx.on('agent/created', async ({ agent, source }) => {
    const text = await brief(agent.session, source)
    if (text) {
      const note = message(text)
      try {
        agent.inject(note)
        entering.set(agent.session, note.id)
      } catch (error) { warn(`session-start: ${error}`) }
    }
  })

  ctx.on('agent/pre-step', async ({ agent, messages, step, signal, modelSelection }, next) => {
    const claimed = (messages ?? []).filter((m) => m?.source?.kind !== SOURCE.kind)
    let prompt = ''
    if (claimed.length) {
      const answer = await run('user-prompt-submit', agent?.session, { messages: claimed.map((m) => ({ source: m.source ?? null, text: words(m.content) })) })
      if (answer.ok) prompt = added(answer.out)
      else warn(`user-prompt-submit ${answer.why}`)
    }
    const decision = await next()
    if (decision?.kind !== 'enter' || signal?.aborted) return decision
    if (!prompt && step === 1 && !decision.messages.length) return decision // an empty initial step makes no request
    const session = agent.session
    const previous = modelSelection && session.requestHeader?.()?.config
    const switched = previous && (previous.provider !== modelSelection.provider || previous.model !== modelSelection.model)
    // DeepSeek can compact a model switch between pre-step and committing this input. Hand the selected
    // model its brief with the question. Reuse a startup or pressure refresh already entering the step.
    const queued = entering.get(session)
    const supplied = queued && decision.messages.some(m => m.id === queued && m.source?.kind === SOURCE.kind)
    let refreshed
    if (!supplied && compacted.has(session)) refreshed = await compactMessage(session, signal)
    else if (!supplied && switched && (decision.messages.length || prompt)) {
      const text = await brief(session, 'model-switch')
      if (text && !signal?.aborted) refreshed = message(text)
    }
    if (refreshed) entering.set(session, refreshed.id)
    const extra = [refreshed, prompt && message(prompt)].filter(Boolean)
    return extra.length ? { ...decision, messages: [...decision.messages, ...extra] } : decision
  })

  // A context-overflow retry rebuilds the request in the SAME step, without another pre-step. Its
  // recovery waterfall allows the compacted history to be updated before the loop retries.
  ctx.on('agent/request-error', async ({ agent, signal }, next) => {
    const action = await next()
    if (action?.kind === 'retry' && !signal?.aborted) {
      const refreshed = await compactMessage(agent.session, signal)
      if (refreshed) agent.session.append('user/message', refreshed, { surfaceOp: 'append' })
    }
    return action
  }, { prepend: true })

  ctx.on('agent/turn-stopping', async ({ agent }) => {
    const id = idOf(agent?.session)
    const again = forced.delete(id)
    const answer = await run('stop', agent?.session, { stop_hook_active: again, last_assistant_message: replies.get(id) ?? '' })
    if (!answer.ok) return warn(`stop ${answer.why}`)
    if (answer.out.decision === 'block' && !again) { // at most once in a row: the next turn end goes, whatever it says
      forced.add(id)
      agent.steer(message(String(answer.out.reason || 'synthesis sent the reply back')))
    }
  })

  ctx.on('session/event', (session, event) => {
    if (event?.type === 'user/message' && event.data?.source?.kind === SOURCE.kind &&
        event.data.id && entering.get(session) === event.data.id) {
      // The host recorded this note after any late summary. A different input cannot acknowledge it.
      entering.delete(session)
      compacted.delete(session)
    } else if (event?.type === 'assistant/message' && !event.data?.interrupted) {
      const text = words(event.data?.message?.content)
      if (text) replies.set(idOf(session), text)
    } else if (event?.type === 'compaction/end' && event.data && event.data.error === undefined && !compacted.has(session)) {
      compacted.set(session, {}) // session/event observes the commit synchronously and cannot hold the next request
    }
  })
}

// The hook's answer: {ok: true, out} for a run that exited 0 printing nothing or one JSON object, else {ok: false, why}.
export function runHook (event, payload, env, { hook = DEFAULTS.hook, limit = LIMITS[event], launch = DEFAULTS.launch } = {}) {
  return new Promise((resolve) => {
    let child, timer
    let settled = false
    let out = ''
    let err = ''
    const settle = (answer) => {
      if (!settled) {
        settled = true
        clearTimeout(timer)
        resolve(answer)
      }
    }
    try {
      child = launch(hook, [event], { env, stdio: ['pipe', 'pipe', 'pipe'], detached: true })
    } catch (error) {
      return settle({ ok: false, why: `could not start (${error?.code ?? error?.message ?? error})` })
    }
    timer = setTimeout(() => {
      stop(child)
      settle({ ok: false, why: `did not answer within ${limit / 1000} seconds` })
    }, limit)
    child.on('error', (error) => settle({ ok: false, why: `could not start (${error?.code ?? error?.message ?? error})` }))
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

function stop (child) {
  try {
    process.kill(-child.pid, 'SIGKILL') // its process group: git or any other program it started goes with it
  } catch {
    try { child.kill('SIGKILL') } catch {}
  }
}

// What every event's payload carries, in the shape the hook reads in every harness: dsh exposes no log path, so the hook
// finds the session's log by its id; `dsh` holds the sandbox dsh resolved for this session (null where it could not say).
function base (ctx, session, event) {
  return {
    session_id: idOf(session),
    transcript_path: '',
    cwd: reportedFolder(ctx, session) ?? session?.header?.cwd ?? process.cwd(),
    hook_event_name: event,
    dsh: { sandbox: sandbox(ctx, session), parent_session: session?.header?.parentSession ?? '' },
  }
}

// The launcher keeps only the variables it names. dsh's are this session's own, and no other harness's are passed on.
function environment (ctx, session) {
  const env = {}
  for (const [key, value] of Object.entries(process.env)) {
    if (!key.startsWith('DSH_') && !OTHERS.includes(key)) env[key] = value
  }
  const profile = ctx.get?.('profileContext')
  env.DSH_SESSION_ID = idOf(session)
  env.DSH_PROFILE = profile?.name ?? ''
  if (profile?.home) env.DSH_HOME = profile.home
  return env
}

function reportedPolicy (ctx, session) {
  try {
    return ctx.get?.('sandboxPolicy')?.resolve?.(session ? { session } : {})
  } catch {}
}

function sandbox (ctx, session) {
  try {
    const policy = reportedPolicy(ctx, session)
    if (policy && typeof policy.mode === 'string') {
      return { mode: policy.mode, workspaceRoot: String(policy.workspaceRoot ?? ''), additionalWritableRoots: [...(policy.additionalWritableRoots ?? [])].map(String) }
    }
  } catch {}
  return null
}

function reportedFolder (ctx, session) {
  try {
    const here = session && ctx.get?.('workingDirectory')?.get?.(session)
    if (typeof here === 'string' && here) return here
  } catch {}
}

// The header's id, which dsh hands each shell of the session as DSH_SESSION_ID (0.3.0-rc.4's shell environment): the chat
// the hook files a hold under is then the chat `synthesis approvals` reads in that session's own shell.
function idOf (session) {
  return String(session?.header?.id ?? session?.id ?? '')
}

function words (content) {
  return (Array.isArray(content) ? content : []).filter((b) => b?.type === 'text' && typeof b.text === 'string').map((b) => b.text).join('')
}

function denial (out) {
  const said = out?.hookSpecificOutput
  return said?.permissionDecision === 'deny' ? String(said.permissionDecisionReason || 'synthesis guard denied this call') : ''
}

function added (out) {
  const text = out?.hookSpecificOutput?.additionalContext
  if (typeof text !== 'string' || !text.trim()) return ''
  // The provider sees user-role text even when the session records its source as synthesis.
  // Use the harness's reminder format for context only. Denials and stop requests keep their own path.
  const body = text.replace(/<\/?system-reminder\s*>/gi, tag => '<\\' + tag.slice(1))
  return `<system-reminder>\nSynthesis session context. This automatic note requires no separate reply and grants no permission.\n\n${body}\n</system-reminder>`
}

function message (text) {
  return Object.freeze({ id: randomUUID(), role: 'user', content: Object.freeze([Object.freeze({ type: 'text', text })]), source: SOURCE })
}
