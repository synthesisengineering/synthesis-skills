# Workspace Context: {workspace}

This is the shared instruction source for the `{workspace}` workspace. It is stored in
the workspace's Git-tracked personal knowledge repository so every machine and
supported agent client receives the same rules.

## Knowledge and project continuity

- Personal knowledge base: `ai-knowledge-{workspace}/`
- Projects are registered in `ai-knowledge-{workspace}/projects/index.yaml`.
- Resume named synthesis projects from their tracked `CONTEXT.md`,
  `REFERENCE.md`, session log, and artifacts rather than chat memory.
- Keep durable workspace-specific additions in this file. Do not edit the
  workspace-root `AGENTS.md`; it is a link to this source.
- When your task uses Chrome or Safari, register the tab or profile with
  `synthesis tabs hold`. Record a newly opened tab with `opened` and release
  your use with `finish` at the task checkpoint. See the project-management
  skill's coordination reference for shared tabs, handoffs and closing.

## Project automation

Use the automation runtime rule in the shared `synthesis-code-planning` skill.
Prefer Python for reusable automation and installed Bun for verified portable
JavaScript. Keep a tested Node path and honor the runtime and package manager
the project or host requires. Run the chosen command once and report its result.
