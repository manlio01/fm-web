# fm-web

A small terminal companion for Apple's `fm` CLI: ask questions about the web,
inspect the sources, and permanently exclude sites you do not want used.

**Early prototype.** Uses the on-device `system` model. This is a separate chat
application, not a plugin installed inside `fm chat`. No additional model download,
Python runtime dependencies, or LLM API key is required.

## Requirements and quick start

- A Mac with Apple's `fm` CLI and an available Apple Intelligence system model.
  Check `fm models` and try `fm respond 'Hello'` first.
- Python 3.10 or newer.
- Internet connectivity for searches and page retrieval.

From this repository:

```sh
python3 -m fm_web chat
```

Or install the command in an isolated environment:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install .
.venv/bin/fm-web chat
```

No package has been published to PyPI. The commands above install this local checkout.

## Example

```text
/web "bombola" "GPL" "10 kg" prezzo
/sources
/block 2
/retry
/blocked
/unblock retailer.example
```

The model answers in English and is instructed to attach `[1]`, `[2]`, etc. to
claims. The application prints the corresponding real retrieved URLs and access
timestamps. Retrieval time is **not** the page's publication date.

Use specific search terms; quotes can substantially improve the free search
backend's relevance. For gas prices, ask separately about cylinder capacity,
refills, cylinder deposits, delivery and location. A retailer's offer is not a
national average.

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
`FM_WEB_CONFIG_DIR` or the global `--config-dir PATH` option. Chat history stays in
memory and is not saved by this application.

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

There is no silent fallback between providers. If search fails, use `/read URL`
or try again. The app never invents a successful search.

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
sent to the selected search provider; selected websites receive page requests and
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

Tests are offline and do not require macOS or Apple Intelligence. Live integration
checks must run separately on a compatible Mac. See [VALIDATION.md](VALIDATION.md).

Small modules: `core.py` contains source policy, retrieval and model orchestration;
`cli.py` contains the terminal interface. Contributions should include regression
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
