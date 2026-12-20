// DeepSeek's opening screen has no history panel. Show the result in the requesting chat's
// composer as soon as its native command completes, including before the first model turn.
window.__ModuleLoader__.load({
  id: 'synthesis-skills-dsh',
  factory: () => ({
    inject: ['sessions', 'commandUi'],
    apply (ctx) {
      ctx.on('command/executed', (sessionId, name, result) => {
        if (!['synthesis-workspace', 'synthesis-catalog'].includes(name) || result.kind !== 'success' || !result.text) return
        const scope = ctx.get('sessions').scope(sessionId)
        const input = scope?.get('conversation')?.input
        if (input) input.for(scope).notify('info', result.text)
      })
    },
  }),
})
