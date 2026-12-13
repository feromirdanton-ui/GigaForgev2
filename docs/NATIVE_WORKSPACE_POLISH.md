# Native workspace: transcript and quick navigation

## Chat

The workspace and floating chat use one message renderer. Prose is kept at a
comfortable line length when there is room, user messages have a separate
surface, and the floating window has an opaque reading surface. Use the copy
control next to a message to copy the original plain text; the copy control on
a code card copies just the snippet. Visible text can also be selected by
mouse. Copy never runs the snippet or opens a link.

Only complete, simple backtick code fences in assistant replies receive code
cards (up to eight blocks in a reply of no more than 65,536 UTF-16 units).
Unknown and partial syntax remains literal. There is no Markdown/HTML
renderer in this path. Ctrl+F still searches the original projected
transcript; the selected message temporarily uses plain text for accurate
highlighting without changing the saved transcript.

## Quick navigation

- **Ctrl+K** opens the picker. **Ctrl+Tab** and **Ctrl+Shift+Tab** switch
  filters without discarding the search term.
- **Up/Down** select a result; **PgUp/PgDn** move by about one viewport
  and stop at the ends. **Enter** opens the selected available result.
- **Esc** closes the picker. With no matches, use the action beneath the
  explanation to reset or widen the search.
- The counter distinguishes the highlighted position, visible result count
  and total when the 60-result display cap applies. Disabled actions explain
  what prevents them; normal workspace guards still apply.

## Reproducing the responsiveness check

Use Python with the checked Qt dependencies from `ci/offline.lock` and
`ci/qt.lock`:

```text
python -I scripts/check_offline.py --suite qt
python -I scripts/benchmark_qml_notifications.py
```

The benchmark uses a real software-rendered Linux Qt window, a fresh synthetic
project with 96 chats and 32 scripted event deliveries. Copy the same script
to the baseline checkout to compare. For the notification change in isolation,
six alternating before/after pairs had identical status, history, role and
evidence digests after each event. Observed QML history-model notifications
changed from 32 to 0; role-model notifications from 32 to 2. Median
synchronous delivery CPU fell from 1,535 to 976 ms per burst; median elapsed
including one Qt event-loop iteration per delivery fell from 3,856 to
3,188 ms. This measures the fixture, not frame rate, model latency or Windows
graphics performance.
