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

## Optional: keep typing `fm chat`

Install the opt-in command wrapper from this checkout:

```sh
python3 -m fm_web install-wrapper
export PATH="$HOME/.local/bin:$PATH"
rehash
fm chat
```

The default destination is `~/.local/bin/fm`. Put that directory before `/usr/bin`
in your shell's PATH for future terminals. Alternatively, choose a writable
**existing PATH directory** with `--bin-dir /path/to/bin`; the installer refuses to
overwrite any existing file or symlink. It does not edit shell configuration or
modify `/usr/bin/fm`.

The wrapper intercepts ordinary text `fm chat`, starts the private Apple model
backend and local provider, and opens Apple's original chat UI. Other commands
(`fm models`, `fm respond`, etc.) are executed by `/usr/bin/fm` with the original
arguments. Ordinary conversations preserve their messages and system instructions,
use the user's language, and stream through the local Apple model server. There
is no web search unless you use `web:` or `read:`.

This remains experimental, not a byte-for-byte replacement for every Apple CLI
feature. Chat options currently supported by the wrapper are `--instructions`/`-i`,
`--ax-screen-reader`, and `--no-ax-screen-reader`. Other options, including explicit
models/providers, `--resume`, `--continue`, and `--tool`, go directly to Apple with
a short notice that web commands are unavailable. Existing default external
providers or non-system models are honored the same way. Native in-chat model
switching and tool changes retain the limitations described below. Token counters
are not authoritative even though ordinary answer text streams.

**Web mode is not sticky.** In native/wrapped `fm chat`, every ordinary message
uses Apple's normal model path, even immediately after a web query. Prior web
command turns and their source-bearing answers are not replayed into ordinary
chat. Use `web:` for each web question; `sources:` still shows the last collected
sources and `retry:` repeats that research. These explicit commands are exceptions
to ordinary chat, not an automatic mode switch. `new:` clears research state.
Blocking/ignoring sources also discards earlier evidence.

To bypass the wrapper at any time:

```sh
/usr/bin/fm chat
```

To uninstall (use the same `--bin-dir` if you chose a custom destination):

```sh
python3 -m fm_web uninstall-wrapper
rehash
```

Uninstall removes only a file carrying our wrapper marker. Your Apple installation,
source rules and saved sessions remain intact. The wrapper pins the Python
interpreter and package/checkout path used during installation: keep that
installation available, or uninstall and reinstall the wrapper after moving it.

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
Use Apple's `/quit` to exit. Ordinary messages use Apple without web evidence;
only explicit web commands use the research path. Natural-language web detection
is not implemented.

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

For ordinary text chat, the provider forwards client messages and system/developer
instructions to Apple's private local server. After web commands, research-bearing
turns are excluded from that forwarded transcript. The explicit research path owns
a separate short in-memory conversation. Source
blocks, exclusions and resets discard earlier research-bearing transcript content.
Restarting the provider does **not** restore research context from old assistant
messages: start a fresh `web:` or `read:` request.

Native `fm chat` saves its own sessions under `~/.fm/sessions/`, independently of
our provider. Blocking clears the provider's evidence and history, but does not
erase Apple's saved transcript or the text already visible in the terminal.

The loopback endpoint uses a per-run bearer token and rejects browser-origin
requests. It supports Chat Completions JSON and SSE responses, with keepalive
comments while working. Ordinary chat forwards Apple's streamed answer text; web research remains buffered
through `fm respond`. Token counts displayed by `fm chat` are not authoritative. Closing/cancelling a client does not immediately cancel an
already running model call; it may finish before the next request is handled.

## Deleting saved sessions

Inside native `fm chat` with fm-web, send one command per message:

```text
sessions: delete others
```

This previews deletion of saved Apple sessions except those associated with this
provider connection. All copies saved during the same connection are protected;
the provider does not receive Apple's exact active-session filename. This does
not affect your Codex conversations or fm-web source rules.

To include the active connection's saved sessions in the preview:

```text
sessions: delete all
```

Each preview lists the filenames and provides a random confirmation token. Send
`sessions: confirm TOKEN` using that token to **permanently delete** the listed
files, or `sessions: cancel` to cancel. No files are deleted by the preview.
New files created after the preview are not included. Changes to other session
files invalidate the preview; autosaves of this connection are allowed for
`delete all`. Unknown formats and symlinks are skipped and counted. The operations
only inspect JSON session files directly inside `~/.fm/sessions/`.

**An open Apple chat may save itself again after deletion**, including when the
confirmation response arrives. To remove all saved sessions without that happening,
close every `fm chat` with `/quit`, then run from the project directory (or an
environment where this package is installed):

```sh
python3 -m fm_web sessions delete-all
```

That command only previews. To perform the deletion:

```sh
python3 -m fm_web sessions delete-all --yes
```

The `--yes` command takes a fresh snapshot; it deletes the eligible files present
when it runs. The installed `fm-web` entry point accepts the same arguments.
The legacy standalone chat does not support `sessions:`; use this terminal command
or the native provider interface.

## Can I enable this inside an already running `fm chat`?

In the tested Apple CLI, `/model` lists only `system` and `pcc`. Switching to
`/model fm-web` from a plain chat reports an unknown model. Even a chat launched
with our provider can switch to `/model system` but cannot switch back to
`fm-web` through that command. Do not use `/model` as a two-way web toggle.

The provider must currently be selected at startup, using the optional wrapper,
`native`, or the command printed by `serve`. Neither path installs a native plugin or modifies Apple's
binary. Once connected, normal messages do not search the web; `web:` and `read:`
explicitly request network access. Ordinary messages do not use the previously retrieved evidence. No dedicated
`web on/off` switch is needed.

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

Inside the legacy standalone companion: `/read URL`, `/new`, `/help`, `/quit`.
Its ordinary messages discuss current evidence without performing a new search;
this differs from native/wrapped `fm chat`, where ordinary messages always use Apple. Use `/web` for fresh research.
Natural-language commands such as “block source two” are **not implemented**;
use the explicit commands above.

## Search language, location and relevance

Searches default to **English**, independently of macOS language, timezone or
region. The fetcher sends `Accept-Language: en`; Bing receives an explicit language
preference and DuckDuckGo uses its worldwide region. No location headers, account
cookies or device locale are sent. Brave receives an explicit search language;
its own default country ranking still applies.

This is a reproducible language preference, **not a guarantee of geographic or
editorial neutrality**. Providers can use the request IP and their own ranking.
Bing's free endpoint may ignore preferences or return irrelevant results. Pages
that explicitly declare another HTML language are excluded from search evidence
and reported in retrieval notes. Pages without language metadata cannot be checked
reliably. Direct `read:` requests respect the URL you supplied regardless of language.

To search in another language, restart the chat with, for example:

```sh
FM_WEB_SEARCH_LANGUAGE=it fm chat
```

This setting also selects the Wikipedia recovery edition. It does not translate
your question. To return to the default, unset `FM_WEB_SEARCH_LANGUAGE` and restart.

For supported English and Italian leadership questions such as `Who is the CEO of OpenAI?`, the search
keeps the organization in focus (`OpenAI CEO`) and rejects generic CEO definitions.
Entity-matching domains receive a ranking preference; this is a discovery heuristic,
not proof of ownership or trustworthiness. The retriever can follow a few same-site
About/Leadership/Structure links, within the current retrieval phase's eight-fetch budget and subject
to all source blocks. Only pages mentioning both the organization and role become
evidence. Excerpt selection retains paragraph boundaries and prioritizes explicit
current-office statements and short role/name fields over historical accounts. The behavior applies to other organizations and supported leadership
roles, not a hardcoded list of people or answers.

These checks are lexical, not a semantic fact-check. Current-role answers can still
be wrong if the retrieved page is outdated; an access timestamp is not a publication
date. Inspect the source, especially when different pages disagree.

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

When a free search fails, returns no relevant results, or exhausts its candidates
without readable evidence, the app
tries Wikipedia's public search API and **reports that recovery in Retrieval
notes**. These are encyclopedic sources, not primary scientific sources. The
original question and requested answer style are preserved for the model; common
formatting instructions are separated from the search query. For example,
`What is a molecule? Give a clear definition using authoritative scientific sources.`
searches for `molecule definition`. Winner questions such as
`Who won the Example Cup in 2026?` search for `Example Cup 2026 winner`;
encyclopedic recovery searches the event name and year. Matching uses whole words,
requires topic coverage, and treats explicit years as constraints. Multiword
queries are checked against fetched page text as well as search results. Winner
excerpts retain event context and favor outcome statements over historical text
and bibliographic entries. These are lexical heuristics, not semantic verification.

For public-office questions, supported roles include president, prime minister,
chancellor, king/queen/monarch, head of state/government and several ministerial
roles. Queries place the country first; recovery searches for the office title.
Exact office titles rank above lists, and titles about different offices, deputies
or spouses are excluded when inappropriate. Current-holder statements and
incumbent fields retain their nearby names and dates. These are bounded English
query patterns, not support for every possible office or phrasing.

For `Where was PERSON born?`, retrieval focuses on `PERSON birthplace`; Wikipedia
recovery searches the quoted person's name. Biography candidates must identify
that person in their title or URL, rather than only mentioning them in a snippet.
Excerpts favor birth statements and preserve infobox labels with their values.
Name ambiguity, alternate names, translated titles and ambiguous page subjects
can still cause misses or incorrect interpretation. No person's name, birthplace
or officeholder answer is hardcoded.

Set `FM_WEB_WIKIPEDIA_FALLBACK=0` to disable this recovery. It is not used with a
Brave API key. The same domain/page blocks apply to Wikipedia and its API. This is
a limited recovery path, not a general replacement for a reliable search API;
network failures or CAPTCHAs can still stop a search. Use `/read URL` when you have
a specific primary source. The app never invents a successful search.

## Evidence quality and limitations

- Reads up to three evidence pages with up to eight page-fetch attempts in the
  initial phase, including same-site leadership discovery. If no evidence is
  available, optional Wikipedia recovery gets up to eight additional attempts
  (sixteen total maximum). A simple lexical
  relevance filter removes clearly unrelated search results; it can miss relevant
  pages using different vocabulary or languages.
- Uses bounded **page excerpts**, not complete page contents. Search snippets help
  rank results but are not supplied to the model as factual evidence.
- Failed, blocked, oversized, JavaScript-only and unsupported pages are skipped.
  Only public HTTP(S) HTML/plain-text pages are intended for `/read`; no login,
  browser automation, PDF rendering or CAPTCHA bypass is included.
- If no readable, permitted evidence remains, no model answer is generated.
  Even with relevant excerpts, the local model may incorrectly abstain. The live
  2026 World Cup example still exhibits this limitation; see `VALIDATION.md`.
- Citation checks validate number references, **not factual entailment**. A model
  can still misinterpret a page, omit citations, or hallucinate. Invalid/missing
  references are prominently flagged. Grouped numeric citations such as `[1, 2]`
  are normalized to `[1][2]` and each source number is checked. The exact abstention `Evidence is insufficient
  to answer this question.` needs no citation; additional claims still do. Links are evidence to inspect, not a claim
  that the answer has been independently fact-checked.
- Web evidence and companion chat are bounded to reduce context usage. Web conversations
  are truncated; there is no persistent conversational memory or exact token-budget
  management yet. Model context errors are surfaced without a cloud fallback.
- Source blocking expresses user preferences, not an objective trust rating.
  Preferred-source rankings and automatic before/after comparisons are future work.

## Privacy and network behavior

Inference runs locally: ordinary chat uses `/usr/bin/fm serve` over a private Unix
socket; web answers use `/usr/bin/fm respond --model system`. Search queries are
sent to the selected search provider and, if the free-provider relevance recovery
is triggered, to Wikipedia; selected websites receive page requests and
your network IP. The local model itself does not receive a browser or shell tool.
No analytics or conversation upload is implemented. Your terminal/shell may retain
output or command history independently of this application.

The fetcher rejects credentials in URLs, non-HTTP schemes, nonstandard ports,
private/loopback addresses and redirects to blocked destinations. Each connection
is pinned to a checked public IP; TLS still validates the original hostname.
Evidence HTML is decoded and converted to text incrementally in 64 KiB chunks.
HTML downloads have a separate 10 MB ceiling; retained extracted text has a
1.5 MB UTF-8 budget (including intermediate formatting separators). Scripts,
styles, SVG and noscript content are discarded, and whitespace is normalized.
The final text size can be slightly smaller after formatting cleanup. Retrieval
notes report downloaded HTML bytes and final text bytes. Large markup can therefore
be accepted when its useful text fits. Exceeding either limit rejects the page;
partial downloads are not used as evidence. Non-HTML and search/API responses
retain their 1.5 MB raw-data limit. All sizes use decimal MB.

This extraction happens in memory, without HTML files or a disk cache. It does not
execute JavaScript or guarantee that menus and other boilerplate are removed.
Links and page language remain available to source discovery and filtering.
The model still receives selected excerpts of at most 1,400 characters per source,
not the entire extracted page. Website text is treated as untrusted model input;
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
`cli.py` contains the terminal interface; `provider.py` adapts it to native `fm chat`;
`backend.py` forwards ordinary conversations and `wrapper.py` provides opt-in command integration. Contributions should include regression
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
