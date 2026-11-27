# Prototype validation

Checked on 2026-11-27 with Python 3.10 and Apple's installed `fm` CLI.

## Offline regression tests

18 tests pass, covering persisted domain and page rules, subdomains, block-by-number,
removal of old conversation evidence, temporary exclusions across retries, unblock,
failed retrieval, invalid citations, malformed policy files, private IP rejection,
redirect policy enforcement, HTML parsing, subprocess input isolation, relevance
filtering, and mocked Bing/Brave search responses.

## Live checks

- `fm respond --model system --no-stream` produced a local response.
- Search for `"bombola" "GPL" "10 kg" prezzo` retrieved public page excerpts and
  produced an English response with numbered source citations.
- Blocking source 1 (www.amazon.it) wrote the rule to a separate temporary test
  configuration. A new Policy instance loaded the rule successfully.
- Retrying the same search excluded the blocked domain. The remaining sources
  included Liquigas and GPL facile; the response correctly reported insufficient
  evidence for a definitive price and noted delivery-area-dependent pricing.
- The initial answer also listed differently sized products from Amazon; although
  sizes were stated, this is an example of why citations alone are not enough to
  guarantee a useful comparison. Price extraction and answer quality need further
  evaluation before calling this production-ready.
- A broad, unquoted search returned poor results. A lexical relevance filter was
  added and tested. Quoted product terms worked better in the live check.
- DuckDuckGo returned HTTP 202 in this environment. No bypass was attempted.
- Installation into an isolated virtual environment successfully built and installed
  the package. The source checkout can also run without installation.

Live pages and search ordering change. These observations are not price claims,
benchmarks, or guarantees of future provider availability. The local model required
execution outside this agent's filesystem/network sandbox. No live Brave API key
was available, so that provider has only mocked coverage.
