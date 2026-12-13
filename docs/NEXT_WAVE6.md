# Wave 6: choose a provider and verify its endpoint

Provider selection is explicit. GigaChat stays the default and keeps its
existing OAuth settings. Other named cloud presets bind their credentials to
their official endpoint. For an OpenAI-compatible gateway select `custom` and
give that gateway its own key. Do not copy a provider's key into a
gateway profile. HTTP is for a keyless loopback server only; remote endpoints
use HTTPS and certificate checks. Do not put keys in a URL or model name.

| ID | API family | API documentation |
| --- | --- | --- |
| `giga` | GigaChat | [Authorization](https://developers.sber.ru/docs/ru/gigachat/api/reference/rest/gigachat-api) |
| `openai` | Chat Completions | [Chat API](https://platform.openai.com/docs/api-reference/chat) |
| `openrouter` | Chat Completions compatible | [Quickstart](https://openrouter.ai/docs/quickstart) |
| `groq` | Chat Completions compatible | [OpenAI compatibility](https://console.groq.com/docs/openai) |
| `deepseek` | Chat Completions compatible | [First API call](https://api-docs.deepseek.com/) |
| `mistral` | Chat Completions compatible | [Chat Completions](https://docs.mistral.ai/inference/conversations/chat-completion) |
| `gemini` | Gemini's OpenAI compatibility API | [Compatibility](https://ai.google.dev/gemini-api/docs/openai) |
| `anthropic` | Claude Messages | [Messages](https://platform.claude.com/docs/en/api/messages/create) |
| `ollama` | Local OpenAI-compatible server | [Compatibility](https://docs.ollama.com/api/openai-compatibility) |
| `lmstudio` | Local OpenAI-compatible server | [Compatibility](https://lmstudio.ai/docs/developer/openai-compat) |
| `custom` | User-selected OpenAI Chat Completions base | Use the gateway's published API base |

A profile ID maps to an environment variable prefix, for example
`GIGAFORGE_OPENROUTER_MODEL` and `GIGAFORGE_OPENROUTER_API_KEY`. Use a model
ID supported by the selected provider. Existing GigaChat setup still uses
`GIGAFORGE_AUTH_KEY`. No provider is registered or provisioned for you.

## Desktop

Open **Provider and model** from Settings or quick navigation. Choose a
preset and exact model ID, then apply it to the current session. The form
shows the name of the expected environment variable, not its value. Applying
a profile does not call the model or probe the server, and the selection is
not written back to persistent settings.

For a remote custom gateway, configure its URL and dedicated key in the
process environment before opening the app. A key is not reused for a
different URL typed into the form. A provider or server change starts a
fresh conversation while keeping prior conversations locally in History.
Finish or save drafts and remove pending attachments before changing the
connection. Reopening old history and sending from it is a separate choice;
the selected provider can receive that conversation's context.

## Verification commands (Windows PowerShell)

Example for a local model that is already downloaded and served by Ollama:

```powershell
$env:GIGAFORGE_PROVIDER = 'ollama'
$env:GIGAFORGE_OLLAMA_MODEL = 'your-installed-model-id'
py -m gigaforge.cli providers
py -m gigaforge.cli smoke --probe
py -m gigaforge.cli models
py -m gigaforge.cli smoke --chat-only
```

- `providers` reports configuration presence and preset IDs **without a
  network request**. It does not print stored keys or arbitrary endpoint URLs.
- `smoke --probe` checks reachability without a key or model request. A 401,
  403 or 405 confirms an HTTP response, not login or model entitlement.
- `models` asks the selected provider for its catalog. Not every compatible
  gateway implements a catalog. With an explicit model use `smoke --chat-only`
  to send the short marker without that catalog step.
- Authenticated smoke sends a small request to the selected backend, so usage
  may be billed by that provider and may be retried under the runtime's retry
  policy. It does not switch providers on failure.

For a custom gateway set `GIGAFORGE_PROVIDER=custom` and use
`GIGAFORGE_CUSTOM_BASE_URL`, `GIGAFORGE_CUSTOM_MODEL` and the separate
`GIGAFORGE_CUSTOM_API_KEY`. Supply the API base, such as a service's `/v1`
prefix, not the full `/chat/completions` URL.

Existing configurations that pointed the old `openai` selection at a gateway
should move to `custom` and the matching environment names. The named
`openai` profile is bound to the OpenAI endpoint. `GIGAFORGE_CA_CERT` may
point to an independently verified CA for HTTPS; the GigaChat development TLS
switch does not disable verification for other providers.

Native Claude Messages supports text, catalogs and token counting. It does
not yet implement streaming, images, native tools or temperature controls.
An OpenAI-compatible server can differ from another one in its catalog,
schema handling and supported model parameters. A preset is not proof of
an account, a particular model or a free quota.

## Run evidence in the desktop

Forge and Orchestrate share one per-window projection of events. Changes arriving
together are coalesced before the next update, and unrelated preference changes
avoid re-reading the event window. Selecting a worker or using the error-only
filter does not move keyboard focus when new evidence arrives.

In six alternating pairs on Qt 6.12.1, the synthetic projection benchmark used
64 notifications and a 250-event retained window. Compared with the two
direct bindings, event-window reads dropped from 256 to 64 (single changes)
or 8 (eight-change bursts). Median change-delivery and projection time was
795 → 216 ms and 798 → 27 ms respectively, with identical projected results.
These are paired fixture measurements, not model latency, frame time or a
whole-app speedup. Reproduce in the locked Qt environment:

```sh
python -I scripts/evaluate_agent_evidence.py --pairs 6
```
