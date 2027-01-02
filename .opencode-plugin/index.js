// synthesis's skills in OpenCode 2.7.0 and newer. setup.py writes a bundle that holds this folder with skills/ beside it, and
// links this folder from OpenCode's plugins folder. Each skill is added as OpenCode's own plugins add theirs, by its
// SKILL.md's path, so that its references and scripts are found beside it.
//
// The guard is a plugin of its own (synthesis/adapters/opencode/guard): a fault here never switches it off.

import { readdirSync, readFileSync, realpathSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'

const SKILLS = join(dirname(dirname(realpathSync(fileURLToPath(import.meta.url)))), 'skills')

export default {
  id: 'synthesis.skills',
  async setup (ctx) {
    const found = skills(SKILLS) // read here, since OpenCode switches off a plugin whose callback throws
    await ctx.skill.transform((editor) => { for (const skill of found) editor.add(skill) })
  },
}

export function skills (folder) {
  const found = []
  for (const id of readdirSync(folder).sort()) {
    const path = join(folder, id, 'SKILL.md')
    try {
      const [, front, content] = /^---\n([\s\S]*?)\n---\n([\s\S]*)$/.exec(readFileSync(path, 'utf8'))
      const description = JSON.parse(/^description: (".*")$/m.exec(front)[1])
      found.push({ id, name: id, description, autoinvoke: true, path, content })
    } catch (error) {
      console.warn(`synthesis: the skill ${id} is left out: ${error?.message ?? error}`)
    }
  }
  return found
}
