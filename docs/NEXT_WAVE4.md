# Wave 4: from provider setup to a repeatable smoke test

Start with the no-key check:

```powershell
py -m gigaforge.cli smoke --probe
```

This sends one direct HTTPS HEAD to each configured GigaChat endpoint. It never uses the
API key, follows redirects, reads provider response bodies, uses a proxy from the
environment, or disables certificate verification. A 401/403/405 can confirm a
reachable URL without proving the credential, API entitlement, or a chat request.
On a proxy-only network the direct probe may fail even when the regular app works.

If the endpoints use a provider CA, download and verify the bundle following the
[official GigaChat certificate instructions](https://developers.sber.ru/docs/ru/gigachat/certificates).
Point only this process at the bundle and repeat the probe:

```powershell
$env:GIGAFORGE_CA_CERT = 'C:\certs\verified-provider.pem'
py -m gigaforge.cli smoke --probe
```

Once trust and reachability are established, `py -m gigaforge.cli smoke` uses the
existing OAuth key, lists models and requests a fixed `pong` test (10 output
tokens). The runtime can retry transport failures. The command does not print the
raw provider text, body, model list, URL, or credentials. A mismatched marker is
a failed smoke, not a successful connectivity claim. Certificate checks stay on
by default; the legacy application development switch is retained, but
authenticated `smoke` rejects that switch unless an explicit CA keeps verification on.

## Integration boundaries

The supplied Jubilee shell did not mount Opus, and its bridge no longer exposes
the required board operations. The isolated component still has its load test,
but the shell must not advertise an inactive command. Reintegrating the board
requires its full bridge and draft/approval handoff; Wave 4 does not restore it.
Public benchmarks and external fixtures are not a sandboxing guarantee. The
provider smoke does not execute benchmark jobs or project code.

Synthetic benchmark test processes now receive a minimal environment rather than
inheriting provider tokens, and patch verification starts from a copy captured
before the pipeline runs, not from its possibly modified Git index or HEAD.
Only trusted fixtures should be run on the host: this is not filesystem,
process or network isolation.

The Jubilee studio validates stored settings and applies active presets without
overriding the user's motion or panel layout. The legacy visual profile schema
still decodes, but older presets whose runtime plugins are not wired are not
listed as available modes. The JavaScript component tests retain their
legacy profile coverage.

## Python symbol index

L0's Python CLI index reuses one normalized UTF-8 snapshot and replaces the
rows for each file in one SQLite transaction. If an unexpected parser or
database error occurs, the previous rows survive. This is per-file atomicity;
the filesystem identity check is not a filesystem-wide transaction.

Reproduce the local CPU benchmark in an installed runtime:

```text
python -m scripts.evaluate_l0_index --iterations 7
```

Matched warm reindexes on Linux: 458.07 → 119.90 ms on one generated UTF-8
module (2,048 symbols) and 291.42 → 190.75 ms across 384 files (3,072 symbols).
The normalized SQLite content hashes matched. These are fixture measurements,
not an end-to-end harness speed claim.
