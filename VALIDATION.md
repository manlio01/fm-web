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

## Native fm chat provider (0.2.0)

31 tests pass, including loopback HTTP JSON/SSE integration, authentication,
browser-origin/Host rejection, model selection, colon commands, conversation
reset, external block-list changes and prevention of old client transcript replay.

Live native-terminal checks used `python3 -m fm_web native`, which launched Apple's
actual `fm chat` with an ephemeral loopback provider and per-run token. `help:`
returned the provider's command list. A real `web:` query returned citations and
retrieval notes inside the native UI; `block: 1` persisted the selected hostname.

The first probe with `--model system` bypassed the custom provider. The launcher
now selects `--model fm-web` instead; the server still calls the local system model.
No global fm configuration was changed. The native CLI saves its own transcripts,
including these test conversations, independently of the provider.

The subsequent `retry:` in the same native chat returned only Liquigas and GPL
facile as sources, excluding the blocked Amazon hostname. It reported insufficient
pricing evidence. Exiting through `/quit` stopped the launcher and provider.

## Command-paste and retrieval diagnostics fix (0.2.1)

36 tests pass. The reported input containing `web: ... sources: block: 1 retry:`
is now rejected before any search or policy mutation, with instructions to send
one command per message. Both single-line and multiline pasted examples are
covered. Failed research now includes filter counts and page retrieval errors.
Blocked candidates no longer consume the eight-page fetch budget. Native command
hints use colon syntax without rewriting source URLs.

## Natural-language definition search (0.2.2)

42 tests pass. The exact reported molecule question is covered: answer-format
instructions are separated from the search query while the original question
still reaches the model. Definition excerpts retain an introductory definition.

Live Bing RSS searches returned unrelated Roblox/MotoGP pages for the full prompt
and unrelated results for shortened English queries. The relevance filter correctly
rejected those pages. A labelled Wikipedia recovery path now handles free-provider
results with no relevant candidates. It can be disabled and respects domain/page
blocks; it does not claim Wikipedia is a primary scientific source.

The original `web: What is a molecule? Give a clear definition using authoritative
scientific sources.` was then run through Conversation with the real local model.
It returned a definition beginning with two or more chemically bonded atoms, with
numbered Wikipedia citations and an explicit recovery notice. Answer quality still
varies; the model can add more caveats than a beginner needs. No Brave key was used.

## Opt-in fm wrapper and ordinary chat forwarding (0.3.0)

51 tests pass, including wrapper routing, installation/uninstallation ownership,
argument preservation, forwarding full ordinary transcripts and instructions,
streamed Apple deltas, and exclusion of stale research evidence after blocks.

Live checks used an isolated wrapper, then the installed wrapper in an existing
PATH directory. `fm models` still invoked Apple's executable. `fm chat` opened
Apple's UI through our provider. With Italian instructions, it answered in Italian,
recalled the instruction's code word and remembered a number from an earlier turn.
The installed wrapper also returned an Italian molecule definition through the
streaming path. Apple's executable and shell configuration were not modified.

Known compatibility limits: the wrapper forwards unsupported chat flags directly
to Apple (including model/provider selection, tools, resume and continue) and prints
a notice that web commands are unavailable for that invocation. Ordinary text
messages preserve the client transcript; once research is used, web evidence uses
the bounded companion path. Token accounting and interactive model/tool switching
are not equivalent to unmodified Apple chat.

In that same installed-wrapper chat, `web: What is a molecule? Give a clear
definition.` returned numbered sources and the labelled Wikipedia recovery notice.
Exiting via `/quit` shut down the provider and its private Apple backend.

## Search language and leadership relevance (0.3.1)

59 tests pass. New regression coverage includes organization-first query planning,
rejection of generic CEO pages and similarly named entities, explicit search
language, same-site leadership discovery, blocked discovered URLs, HTML language
checks and excerpts containing both organization and requested role.

Live reproduction: Bing returned generic Italian CEO pages for the full question,
even with English search parameters. Query planning changed `Who is the CEO of
OpenAi?` to `OpenAi CEO`; retrieval discovered `/about/` and then `/our-structure/`
from OpenAI's public site. The local model answered Sam Altman with a citation to
`https://openai.com/our-structure/`. No person/company answer was hardcoded. Generic
CEO pages were excluded. This is an observed answer as of the test date, not a
permanent assertion about a role-holder.

English defaults avoid reliance on device locale, but cannot eliminate provider
IP-based ranking. Mismatched declared HTML languages are excluded from search
results; pages without language metadata remain a limitation. Brave parameters
are covered by mocks, not a live API-key test.

## Non-sticky native web routing and current-office excerpts (0.3.2)

64 tests pass. Native/wrapped ordinary messages now always route through Apple's
backend even with active sources. Web command turns and their assistant output
(including `sources:` lists) are excluded from ordinary-chat input. Regression
tests verify no search call or research-model call on this path.

The FIFA reproduction exposed two independent retrieval failures: Italian questions
were not normalized, and keyword ranking favored historical presidents over the
current holder. Supported Italian and English leadership questions now share a
query plan; paragraph-based excerpts favor explicit current-role statements and
short office/name fields. Same-site discovery also recognizes nested president
and organisation paths without following fragment-only links.

Live `web: chi è il presidente fifa` returned Gianni Infantino with a citation to
the retrieved Wikipedia FIFA page. Official FIFA pages were empty or lacked usable
role text in this fetcher; this result is not claimed to be primary-source verified.
The algorithm contains no hardcoded FIFA president name. Retrieval still depends on
search provider quality and readable pages; this is not a general reliability guarantee.

## 0.3.3 — topic coverage and event evidence

71 regression tests cover whole-word topic matching, explicit years, general
winner query planning, currency/NGO false positives, fetched-page topic checks,
encyclopedic recovery, event context and outcome excerpts, and exact abstention
handling. Existing native-chat routing tests remain included.

Live reproduction: `who won the world cup in 2026?` now rejects the currency
results and recovers the Wikipedia final page. The main tournament page exceeds
the existing 1.5 MB fetch limit. The final excerpt includes the event date and the
statement identifying the winning team, instead of historical background alone.
However, the local Apple model still returned the exact insufficient-evidence
abstention in the final live test, even with current date and explicit instructions
to use post-training evidence. This is a retrieval improvement, NOT a successful
end-to-end answer for that example. No event winner is hardcoded. Free-provider
quality, lexical matching, excerpt truncation and model interpretation remain
limitations. Recovery still runs only when initial search-result filtering finds
no relevant candidates, not when all relevant candidates later fail to fetch.

## 0.3.4 — explicit saved-session deletion

84 tests pass, including 13 new session-management regressions. All destructive
tests use temporary directories. Coverage includes preserving active-connection
copies, explicit confirmation, cancellation, invalid tokens, changed files,
active-chat autosaves, newly created files, symlinks, unknown formats, native
system sessions without a provider, CLI preview/--yes, conversation reset, and
keeping session commands out of ordinary model input.

A live native `fm chat --ax-screen-reader` check exercised `sessions: delete others`
and `sessions: cancel`. The first preview preceded the new chat's initial save;
the next preview correctly preserved that saved active session. Cancellation
reported no files deleted. No real saved sessions were deleted. The live test
itself creates a saved test conversation through Apple's normal autosave.

Deletion is permanent after confirmation. The active connection URL is used to
protect all saved copies from that connection, because Apple's provider requests
do not expose the active filename. `delete all` cannot prevent an open Apple chat
from saving itself again; the terminal `sessions delete-all --yes` command is
provided for use after closing all fm chats. Changes to other previewed files
abort deletion before any removal; filesystem errors during removal may leave a
partial deletion, reported with a count. Source policies and Codex chats are not
targeted. No cloud API or model is involved in session management.


## 0.3.5 — stream HTML into text before applying the text budget

94 tests pass, including 10 new HTML extraction tests. Coverage includes HTML
larger than the old 1.5 MB limit with small visible text, excessive visible UTF-8
text, the separate 10 MB download cap, multibyte characters/entities/tags split
across chunks, quoted and unknown charsets, XHTML, raw search/API responses,
metadata preservation and the complete HTTP-to-research-to-model path with a
synthetic large page. Existing redirect/source-policy tests remain passing.

Live retrieval of https://en.wikipedia.org/wiki/2026_FIFA_World_Cup downloaded
2,756,446 HTML bytes and produced 152,259 bytes of normalized UTF-8 text. The
language was preserved as en and 4,815 links were retained. No full HTML string
was returned or written to disk. This confirms that the page formerly rejected
at 1.5 MB is now readable; it does not establish answer quality for any question.
The 1,400-character evidence excerpt budget is unchanged.

## 0.3.6 — public offices and birthplaces

107 regression tests pass. New coverage checks public-role query plans, exclusion
of relatives/different people and different offices, incumbent/birth infobox
context, birth statements about a person rather than their parent, conditional
versus current-office statements, recovery after fetch/provider failures, recovery
budget after eight failed fetches, retained source blocks, and grouped citations
including invalid source numbers. Answers are not hardcoded in production code;
unit fixtures use fictional people/countries.

Baseline live tests of Canada's prime minister, France's president, Marie Curie's
birthplace and Alan Turing's birthplace all failed to produce a usable answer:
insufficient evidence, no readable sources, or a wrong birthplace inferred from
a relative's biography. After the changes, all four returned a named answer with
citations matching the retrieved passages. Four additional live questions tested
the UK king, Italy's president, Ada Lovelace's birthplace and Nelson Mandela's
birthplace; all also returned answers supported by their retrieved passages.
A repeat eight-question run returned cited answers without citation-check warnings.
The final title-parser correction was then covered by the complete regression
suite; it distinguishes a prime minister's page from a president's page.

Live sources were principally Wikipedia, including office and biography pages.
These are observed retrieval/model outcomes, not independent fact-checking or a
broad accuracy benchmark. Alternate names, ambiguous people, stale pages, unseen
role phrasings and model variability remain limitations. Recovery remains opt-out
and disabled when a Brave API key is configured. It now also handles empty/error
responses and readable-evidence failures, with eight additional fetch attempts
(maximum sixteen total). Model weights and ordinary-chat routing are unchanged.
