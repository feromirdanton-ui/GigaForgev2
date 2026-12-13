# Wave 5: navigate, choose a mode, inspect the run

## Quick navigation

Open **Ctrl+K** from the desktop to search the current workspace. Use
`>` for commands, `/` for file names, `@` for chat titles and `#` for
roles. Arrow keys move the selection and Enter opens the selected result.
Files with the same name show their project-relative paths; the palette
does not index file bodies. The editor and chat keep their existing draft
and unsaved-change guards. Back and forward navigate workspace pages via
**Alt+Left/Right**. Selecting a role opens its filtered catalog view, not a run.

## Desktop mode selector

The shared Chat / Agent / Goal selector works in the main composer and the
floating chat. Tab enters at the active mode; Left/Right moves focus, Home/End
jumps to the first/last item, and Enter or Space changes the mode. Exploring the
selector does not run a task or submit a draft. The control is locked during
an active run. It reduces visual detail in narrow layouts while keeping a
localized accessible name, description and checked state.

- **Chat** is the conversational mode.
- **Agent** is for a single task with result verification.
- **Goal** works across cycles within configured limits, not until guaranteed
  success.

The native Qt regression opens the real offline application, navigates chat
history, changes the mode using the keyboard and confirms the draft is intact.
The component test also checks the accessibility role and selected state.

## Terminal distinctions

`gigaforge chat -m /mode` reports the backend that is actually active.
`gigaforge chat --offline` produces only local, labeled simulations.
A missing provider does not change Chat into a task engine. `chat --loop`
is no longer a runnable CLI queue: a conversation reply must not mark a
coding task complete. For an explicit single task use `gigaforge run` or
`gigaforge goal`. The Python queue helper still accepts explicitly
composed task-capable backends.

## Agent activity and trace

The graph and Orchestrate page use the same event projection. Catalog roles
are not counted as agents active in a run. A dispatch count does not create
named workers, and a stopped run without a finish event does not imply
success. Select an agent to inspect its evidence or switch back to all
events. The graph pages through larger groups. The trace is scoped to the
current turn and the bridge's recent 250-event window, with demo events
labeled separately. This projection does not display raw provider errors.

## Headless CI

The Ubuntu Qt runner imports EGL even with the software renderer. Its CI job
installs the required EGL/GL and XKB runtime libraries plus a fallback font
before running the locked Qt suite. The default non-Qt job remains separate.
