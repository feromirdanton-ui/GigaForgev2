# GigaForge Next: wave 3

Reference: `cee72ece7f7496ae14f2038194fa1337b7398459`.

## Connect to GigaChat with verification enabled

For a new setup, use the [provider's current base URL](https://developers.sber.ru/docs/ru/gigachat/api/reference/rest/gigachat-api),
`https://api.giga.chat/v1`. Existing setups with an explicit legacy
`GIGAFORGE_BASE_URL` or `GF_CLIENT__BASE_URL` should update that value locally.
No saved settings are migrated automatically.

If the endpoints require a private CA, follow the
[provider's certificate instructions](https://developers.sber.ru/docs/ru/gigachat/certificates)
and set `GIGAFORGE_CA_CERT` to an independently verified bundle for this app.
The explicit bundle now goes to the built-in OAuth and API clients and to
the optional official SDK. Don't disable TLS or install a CA system-wide just
to make a test pass. The existing explicit development-only verification
override remains supported; a configured bundle takes precedence for the
GigaChat provider.

Run `py -m gigaforge.cli smoke` (Windows) or
`python -m gigaforge.cli smoke` (other platforms) from an installed
environment with your own GigaChat credential configured securely. This is
a real authenticated test: OAuth, model listing and a short synthetic
completion, subject to provider quota and retry policy. Don't pass the key
on the command line, include it in bug reports, or commit it. The offline
protocol regression suite does not require credentials or network access.

## Transport and catalog checks

The built-in sync and async stream paths frame bytes before decoding UTF-8.
The offline tests split Cyrillic, emoji, CRLF and multi-line events at
arbitrary network boundaries. The 1 MiB cap is per normalized pending event,
not a whole-response budget. Oversized events fail without retrying the stream.

The Qt model picker distinguishes live, cached, configured and offline catalogs.
Connection feedback does not display raw provider errors. A loaded catalog may
still include configured entries that weren't checked for availability.

Run `python -I scripts/check_offline.py --suite protocol` in the locked
[test environment](OFFLINE_CHECKS.md) for the mock CLI/OAuth, compatible
transport, TLS and diagnostic redaction checks. The default gate also runs
the SSE regressions.

## What was and wasn't verified

The local regressions exercise application transport and UI code with
synthetic inputs. A hosted smoke was stopped at the keyless HTTPS preflight:
the external route returned an upstream 503 and could not establish the
provider-specific trusted chain. That is not an authentication failure or
proof of a provider-wide outage. No credential was sent and no model
completion was attempted on that route.
