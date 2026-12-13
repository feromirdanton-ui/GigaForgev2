# Chat continuity and long-history projection

Recent-chat navigation keeps unsent text and selection local to the app
window. Named chats get separate draft slots; there is one slot for an
unsent new chat. The main and floating inputs have separate text. Nothing
is written to disk by draft recovery, restored across workspace/provider
boundaries, or sent by a navigation action. Mode changes and attached
files retain their existing safeguards; staged files block opening a
different chat or changing project until they are explicitly removed or
sent. This is draft recovery during one desktop session, not restart
recovery or a sync service.

The desktop still displays the newest 250 events. Opening a chat now
parses the file in order but retains only the display suffix before
creating event objects. Malformed individual records do not hide the rest
of the conversation. The runtime can still load the full usable history
when needed; the application does not rewrite, truncate, or delete
saved transcripts. Invalid file encodings still report a read failure.

## Local measurement

The real Qt bridge opened a synthetic 24,000-event conversation on Linux
with the history sidebar already warm. Two baseline/candidate process
pairs (AB/BA), five timed opens per process: baseline process medians
were about 152 and 162 ms, candidate medians about 67 and 71 ms. Peak
Python allocations measured separately with tracemalloc were about
32.5 MiB vs 9.0 MiB. All 250 displayed events hashed identically in all
timed runs. This does not measure total process RAM, Windows responsiveness,
startup, file decoding in the agent runtime, or inference.

Reproduce with `python -I scripts/benchmark_transcript_open.py` using
the Qt gate interpreter. Copy the same script into both checkouts. Run
alternating fresh processes and compare the output digests before timings.
