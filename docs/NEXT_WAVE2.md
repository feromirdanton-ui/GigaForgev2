# GigaForge Next: wave 2

Reference: `cf94b72666f4797e704d35ce01e44958940b915a`.
This iteration strengthens existing recovery, makes local transcripts easier
to navigate, and provides a fixed offline performance comparison. It is not
an end-to-end model ranking.

## Try it locally

- **Chat:** open a conversation and press **Ctrl+F**. This is separate from
  **Ctrl+H**, which searches conversation titles in the current project.
- **Checks:** follow [the locked offline checks](OFFLINE_CHECKS.md). The native
  gate now includes real interruption and restart tests using synthetic tasks.
- **Performance:** see the performance instructions in
  [the offline checks](OFFLINE_CHECKS.md). Compare the same workload on both
  revisions; noisy latency changes alone do not prove improvement.

## Recovery behavior

A native checkpoint must identify the original isolated workspace and runtime
environment before a resume can repair the saved record or continue to
verification. A conflicting saved record is not silently replaced. A committed
publication can repair its missing history without executing the author,
verifier, or approval again. A committed author result resumes at verification
with the same lifetime budget and still needs fresh approval where configured.

Existing journals that already carry the canonical workspace path do not need
a schema migration. Journals that cannot establish this binding require manual
reconciliation. Stop other writers before recovering: checking the journal
and atomically updating its JSON record is not a cross-process transaction.
SQLite may still manage its normal WAL and shared-memory sidecar files.

## Release boundaries

The checks use synthetic local inputs and no provider credentials. Native
checkpoint recovery does not introduce automatic replay of external effects.
A provider-free benchmark does not measure model quality, provider latency,
or cost per completed task. Offscreen Linux Qt validation does not replace a
Windows launcher, GPU, or screen-reader check.
