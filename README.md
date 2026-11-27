# fm-web

A small terminal companion for Apple's `fm` CLI: ask questions about the web,
inspect the sources, and permanently exclude sites you do not want used.

**Early prototype.** Uses the on-device `system` model. Run it inside the native
`fm chat` interface through a local provider, or use the standalone companion chat. No additional model download,
Python runtime dependencies, or LLM API key is required.

## Requirements and quick start

- A Mac with Apple's `fm` CLI and an available Apple Intelligence system model.
  Check `fm models` and try `fm respond 'Hello'` first.
- Python 3.10 or newer.
- Internet connectivity for searches and page retrieval.

From this repository:

```sh
python3 -m fm_web native
```

Or install the command in an isolated environment:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install .
.venv/bin/fm-web native
```

No package has been published to PyPI. The commands above install this local checkout.

## Use the native `fm chat` interface

`python3 -m fm_web native` starts a private loopback provider on an automatically
chosen port, launches Apple's actual `fm chat`, and stops the provider when the
chat exits. No global `fm` configuration is changed.

Inside native chat, use colon commands. **Send one line at a time and wait for the
response before sending the next. Do not paste the whole example as one message:**

```text
help:
web: What is a molecule? Give a clear definition.
sources:
block: 1
retry:
blocked:
```

All source controls below have colon equivalents (`ignore:`, `unblock:`, `new:`).
Use Apple's `/quit` to exit. Ordinary messages discuss current evidence without
performing a new search. Natural-language web detection is not implemented.

To start the components separately:

```sh
python3 -m fm_web serve
```

The server prints a ready-to-run `fm chat` command containing its local URL and
random authentication token. Keep it running and paste that command into another
terminal. It selects `--model fm-web`: **using `--model system` bypasses the custom
provider in the tested Apple CLI**, even when a provider URL is supplied. `fm-web`
is a routing name; the backend still uses Apple's local `system` model.

One server is intended for one active chat. Start separate `native` processes for
independent conversations. Do not set this provider as `fm`'s global default;
the launcher rejects an existing default external provider to avoid accidental
recursion or cloud routing. It never resets user configuration automatically.

The provider owns its short in-memory conversation and does not replay incoming
assistant transcripts. A new or changed client conversation resets that state;
resuming an old native transcript after restarting the provider does **not** restore
its research context. Start a fresh `web:` or `read:` request. Client system/developer
instructions are not forwarded; the companion's evidence instructions apply.

Native `fm chat` saves its own sessions under `~/.fm/sessions/`, independently of
our provider. Blocking clears the provider's evidence and history, but does not
erase Apple's saved transcript or the text already visible in the terminal.

The loopback endpoint uses a per-run bearer token and rejects browser-origin
requests. It supports Chat Completions JSON and SSE responses, with keepalive
comments while working. Generation is still buffered through `fm respond`; this
is **not token-by-token streaming**, and token counts displayed by `fm chat` are
not authoritative. Closing/cancelling a client does not immediately cancel an
already running model call; it may finish before the next request is handled.

## Can I enable this inside an already running `fm chat`?

In the tested Apple CLI, `/model` lists only `system` and `pcc`. Switching to
`/model fm-web` from a plain chat reports an unknown model. Even a chat launched
with our provider can switch to `/model system` but cannot switch back to
`fm-web` through that command. Do not use `/model` as a two-way web toggle.

The provider must currently be selected at startup, using `native` or the command
printed by `serve`. Neither path installs a native plugin or modifies Apple's
binary. Once connected, normal messages do not search the web; `web:` and `read:`
explicitly request network access. Follow-up messages can still use previously
retrieved evidence. There is no dedicated `web on/off` switch yet.

## Standalone companion example

Run `python3 -m fm_web chat` to use the original standalone interface.

```text
/web What is a molecule? Give a clear definition.
/sources
/block 2
/retry
/blocked
/unblock retailer.example
```

The model answers in English and is instructed to attach `[1]`, `[2]`, etc. to
claims. The application prints the corresponding real retrieved URLs and access
timestamps. Retrieval time is **not** the page's publication date.

Ask a focused question and use the source links to check the answer. A request
for authoritative sources does not guarantee that every result is a primary
source; encyclopedic recovery is explicitly labelled.

## Source controls

- `/block example.com`: persistent domain block, including all subdomains.
- `/block https://example.com/article`: persistent exact page block.
- `/block 2`: persistently block the hostname of source 2 and its subdomains.
  To block the whole parent domain instead, name it explicitly.
- `/ignore 2` or `/ignore https://example.com/article`: temporary page exclusion,
  retained during `/retry`, cleared at the next new `/web`, `/read`, or `/new`.
- `/unblock example.com`: remove that exact saved rule. Broader rules still apply.
- `/blocked`: list saved rules.

Blocks are enforced in code before fetching pages and on every redirect.
Blocking or ignoring clears **all current evidence and conversational history**,
including old model summaries, so excluded content cannot be reused from them.
`/retry` then runs the original search again. Previously printed terminal output
is not erased. Rules are loaded when the application starts; restart other open
instances after changing a rule.

Page rules ignore URL fragments and normalize hostnames and default ports. Paths
and query strings are otherwise exact; URL aliases are not automatically inferred.

Rules are stored in `~/.config/fm-web/sources.json`. Override using
`FM_WEB_CONFIG_DIR` or the global `--config-dir PATH` option. Provider/standalone chat history stays in
memory and is not saved by this application; native `fm chat` saves its own sessions.

## Other commands

```sh
python3 -m fm_web ask 'your search question'
python3 -m fm_web read https://example.com/article
python3 -m fm_web block example.com
python3 -m fm_web blocked
```

Inside chat: `/read URL`, `/new`, `/help`, `/quit`. Ordinary messages discuss the
current evidence without performing a new search. Use `/web` for fresh research.
Natural-language commands such as “block source two” are **not implemented**;
use the explicit commands above.

## Search providers

The default is Bing's public RSS search endpoint. It needs no key, but its
availability, relevance and response format are not guaranteed. This is an
experimental convenience backend, not an official supported search API.

Optional DuckDuckGo HTML search:

```sh
FM_WEB_SEARCH_PROVIDER=duckduckgo python3 -m fm_web chat
```

It can return CAPTCHAs or HTTP 202. The app does not bypass these restrictions.

For an API-backed search provider, set `BRAVE_SEARCH_API_KEY` in your environment;
this takes precedence over the free providers. Obtain your own key from
[Brave Search API](https://brave.com/search/api/). Provider charges or quotas may
apply. The Brave integration has unit coverage but has not been tested with a
live key in this prototype.

When a free search returns results but none pass the relevance filter, the app
tries Wikipedia's public search API and **reports that recovery in Retrieval
notes**. These are encyclopedic sources, not primary scientific sources. The
original question and requested answer style are preserved for the model; common
formatting instructions are separated from the search query. For example,
`What is a molecule? Give a clear definition using authoritative scientific sources.`
searches for `molecule definition`.

Set `FM_WEB_WIKIPEDIA_FALLBACK=0` to disable this recovery. It is not used with a
Brave API key. The same domain/page blocks apply to Wikipedia and its API. This is
a limited recovery path, not a general replacement for a reliable search API;
network failures or CAPTCHAs can still stop a search. Use `/read URL` when you have
a specific primary source. The app never invents a successful search.

## Evidence quality and limitations

- Reads up to three pages from at most eight search candidates. A simple lexical
  relevance filter removes clearly unrelated search results; it can miss relevant
  pages using different vocabulary or languages.
- Uses bounded **page excerpts**, not complete page contents. Search snippets help
  rank results but are not supplied to the model as factual evidence.
- Failed, blocked, oversized, JavaScript-only and unsupported pages are skipped.
  Only public HTTP(S) HTML/plain-text pages are intended for `/read`; no login,
  browser automation, PDF rendering or CAPTCHA bypass is included.
- If no readable, permitted evidence remains, no model answer is generated.
- Citation checks validate number references, **not factual entailment**. A model
  can still misinterpret a page, omit citations, or hallucinate. Invalid/missing
  references are prominently flagged. Links are evidence to inspect, not a claim
  that the answer has been independently fact-checked.
- Evidence and recent chat are bounded to reduce context usage. Long conversations
  are truncated; there is no persistent conversational memory or exact token-budget
  management yet. Model context errors are surfaced without a cloud fallback.
- Source blocking expresses user preferences, not an objective trust rating.
  Preferred-source rankings and automatic before/after comparisons are future work.

## Privacy and network behavior

Inference runs locally through `fm respond --model system`. Search queries are
sent to the selected search provider and, if the free-provider relevance recovery
is triggered, to Wikipedia; selected websites receive page requests and
your network IP. The local model itself does not receive a browser or shell tool.
No analytics or conversation upload is implemented. Your terminal/shell may retain
output or command history independently of this application.

The fetcher rejects credentials in URLs, non-HTTP schemes, nonstandard ports,
private/loopback addresses and redirects to blocked destinations. Each connection
is pinned to a checked public IP; TLS still validates the original hostname.
Responses are bounded to 1.5 MB. Website text is treated as untrusted model input;
this reduces exposure but is not a proof against prompt injection.

Configuration writes are atomic. Run only one instance while editing source
preferences to avoid concurrent updates overwriting each other.

## Development

```sh
python3 -m unittest discover -s tests -v
```

Tests are offline and do not require macOS or Apple Intelligence. HTTP integration
tests bind only to loopback, so they require permission to open local sockets. Live integration
checks must run separately on a compatible Mac. See [VALIDATION.md](VALIDATION.md).

Small modules: `core.py` contains source policy, retrieval and model orchestration;
`cli.py` contains the terminal interface; `provider.py` adapts it to native `fm chat`. Contributions should include regression
tests for source exclusion behavior.

## Related projects

[apfel-mcp](https://github.com/Arthur-Ficial/apfel-mcp) provides web tools for apfel;
[apple-fm](https://github.com/brianwestphal/apple-fm) offers another Foundation Models
CLI; [pi-apple-fm](https://github.com/adstastic/pi-apple-fm) integrates Apple's CLI
with Pi. This project focuses on source controls around the built-in `fm` command.
It does not copy their implementation and is not affiliated with Apple.

## License

MIT. Apple's CLI and model remain subject to Apple's terms; no Apple model weights
or binaries are distributed here.
