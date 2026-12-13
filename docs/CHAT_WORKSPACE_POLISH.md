# Chat-first workspace and recent-history refresh

The default Chat view makes the conversation and composer primary. The
agent graph and contextual detail remain separate controls rather than
mandatory columns. The graph can open as a side panel when there is room
or temporarily take the main pane in a compact workspace. Escape returns
to the conversation. Prompt submission and orchestration are unchanged.

## Reading space

Logical pixels measured in the Qt desktop entry point with the same
synthetic conversation, fresh settings, 222 px sidebar and software
rendering. Both optional panes were left at each release's default.
The new reading column is deliberately capped on wide windows.

| Window | Previous transcript viewport | New transcript viewport |
| --- | ---: | ---: |
| 1024 × 740 | 706 × 299 | 710 × 402 |
| 1280 × 800 | 656 × 359 | 966 × 462 |
| 1540 × 980 | 492 × 525 | 1089 × 642 |
| 1914 × 1010 | 802 × 511 | 1171 × 672 |

## History timings

The Qt bridge now orders local files before parsing, reads only enough
valid histories to fill the existing 100-row sidebar, and reuses bounded
display summaries. It rereads and hashes visible transcript files before
reusing a summary, so mtime and size are not trusted as content identity.
The cache stays in memory; title overrides still come from their existing
sidecars.

Median elapsed time of the real bridge actions, in milliseconds. Ten paired,
alternating Linux runs with PySide6 Essentials 6.12.1 and CPython 3.12.16;
120 events per synthetic chat. All 80 result pairs had matching hashes
over the complete sidebar rows, including titles, counts and active row.

| Chats | Action | Before | After |
| ---: | --- | ---: | ---: |
| 24 | First refresh | 7.19 | 7.03 |
| 24 | Warm new chat | 6.76 | 1.15 |
| 240 | First refresh | 67.84 | 29.46 |
| 240 | Open existing chat | 66.17 | 5.82 |
| 240 | Warm new chat | 66.29 | 4.90 |
| 240 | Refresh after one append | 67.45 | 5.16 |

The small cold case did not show a reliable improvement. These timings do
not measure process startup, Windows/LAN disk behavior, FPS or inference.
Use `python -I scripts/benchmark_chat_history.py` with the Qt gate
interpreter, running the same script in the earlier checkout for comparison.
