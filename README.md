# Kubernetes docs assistant (1.27 vs 1.31)

An assistant that answers questions about Kubernetes using only the official
documentation, from two releases. It shows exactly where every claim came from,
says "the docs don't cover this" instead of guessing, and points out when the two
releases disagree.

## In 60 seconds

**The problem.** Company chatbots over product manuals look great in a demo, then
fail in a quieter way: they answer questions the manual never covers, or answer
from an older version of the manual, and they sound sure of themselves. People
forgive "I don't know". They don't forgive a confident wrong answer.

**What I built.** Picture a careful librarian with two editions of the same
manual. Ask a question, and the librarian looks it up in both editions, opens the
matching pages side by side, and answers only with sentences it can point to, word
for word. If it can't find support, it says so.

**How well it works.** The headline is holdout3: 12 questions whose facts I picked
and checked myself, frozen before the last round of changes. Its honest unseen score
is the first column; one bug it exposed (S-06) was then fixed, so the second column
is no longer unseen.

| Holdout3 (12) | Unseen | After the S-06 fix |
|---|---|---|
| Correct answers | **83.3%** (10 of 12) | 91.7% (11 of 12) |
| Questions it should refuse, refused | **3 of 3** | 3 of 3 |
| Good questions wrongly refused | **1 of 9** | 0 of 9 |
| Version questions with both releases cited | **2 of 2** | 2 of 2 |
| Quotes that match the source exactly | **100%** | 100% |

Across all six question sets (101 questions), nothing that should be refused was
answered and no good question is wrongly refused. The misses are answers that leave
out a detail.

Asked the way real users type, it is weaker: on 15 user-style questions frozen before
the query rewrite and the second look were written, it answers 73.3% correctly and wrongly refuses 2 of 15. That's
the main open issue (see [Real-user wording](#real-user-wording)).

**How it got there.** Week one built and measured it in three runs. Week two, after
a first review, removed what didn't earn its place and fixed what the misses showed,
measuring each change on questions frozen before it:

```mermaid
flowchart LR
    W1["Week one<br/>test 64% → 75% → 86%"] --> C["Clean up<br/>same scores"]
    C --> F1["Retry, quote fixes,<br/>stage notes<br/>holdouts 70→95%, 69→85%"]
    F1 --> U["Real-user wording<br/>search 100% → 73%"]
    U --> RW["Query rewrite<br/>no wrong refusals<br/>at the search gate"]
    RW --> P["Prompt change<br/>fixed 3, broke 3<br/>not merged"]
    P --> S["Stage-line fix<br/>holdout3 83% → 92%"]
    S --> L["Second look before refusing<br/>user-style 40% → 73%"]
```

## How an answer is made

```mermaid
flowchart TD
    Q["A question comes in"] --> G{"Empty, not English, or names a<br/>setting that exists in neither release?"}
    G -->|yes| X1["Refuse, and say why"]
    G -->|no| S["Search the 1.27 docs and the 1.31 docs separately"]
    S --> W{"Anything relevant found?"}
    W -->|no| X2["Refuse: the docs don't cover this"]
    W -->|yes| T["Pair each passage with its twin<br/>from the other release"]
    T --> D["The AI drafts sentences,<br/>each with a quote from a passage"]
    D --> V["Code checks every sentence: is the quote really there,<br/>and do its numbers and maturity words match?"]
    V --> R{"Did checking drop a whole release,<br/>or was a passage cut short?"}
    R -->|yes| Y["Ask once more with full passages,<br/>adding only what was missing"]
    R -->|no| K{"Did any sentence survive?"}
    Y --> K
    K -->|no| X3["Refuse, and explain what's missing"]
    K -->|yes| F["Add, quoted from the docs: the other release's feature state<br/>if it differs, and alpha/beta status if the answer left it out"]
    F --> A["Answer, with a 1.27 or 1.31 label on every claim"]
```

The key idea: **the AI writes a draft, but plain code decides what you see.** That's
why every quote in an answer is guaranteed to be an exact copy of the documentation.

## Run it

**One command with Docker.** Unzip, then from the project folder:

```bash
LLM_API_KEY=your-groq-key docker compose up --build
```

The first build takes 10–20 minutes, because it builds the search index inside the
image. Then open **http://localhost:8080**. A free key comes from console.groq.com;
you can also put it in a `.env` file instead.

**Without Docker** you need Python 3.12 and the same key:

```bash
python3.12 -m venv .venv && source .venv/bin/activate
pip install torch==2.15.0 --index-url https://download.pytorch.org/whl/cpu
make setup
cp .env.example .env      # add your key to LLM_API_KEY
make ingest               # builds the search index (~10 min on a laptop CPU)
make serve                # http://localhost:8080
```

The web page shows each claim with a 1.27 or 1.31 marker; click one to see the
source passage with the quoted words highlighted. The API itself:

```bash
curl -s localhost:8080/ask -H 'content-type: application/json' \
  -d '{"question": "How many minor versions may the kubelet lag behind kube-apiserver?"}'
```

Add `"version": "1.27"` or `"1.31"` to search only one release.

| Command | What it does |
|---|---|
| `make eval` | Runs all four question sets and writes `eval_report.json` |
| `make recall` | Measures search on its own, for each search mode |
| `make smoke` | Runs the brief's edge cases against a running server |
| `make check` | Lint, type checks and tests (also runs on GitHub on every push) |

All settings are environment variables (see `.env.example`), and dependencies are
pinned to the versions the numbers here were measured with.

## The documents

From `github.com/kubernetes/website`, fetched 2026-11-25:

| Release | Branch | Commit | Pages |
|---|---|---|---|
| 1.27 | `release-1.27` | `f173f35` | 335 |
| 1.31 | `release-1.31` | `11f92a0` | 357 |

From each branch I took `content/en/docs/concepts/`, `content/en/docs/tasks/` and
`content/en/releases/version-skew-policy.md`. For 1.31 I also read the
feature-gate files, but only to look up whether a feature is alpha, beta or
stable; they aren't indexed as pages. The corpus is committed in `corpus/`, and
`corpus/MANIFEST.json` records the full commit hashes. `make fetch` pulls the same
paths again.

## The choices, and why

**Splitting the docs.** Each page is split at its headings, because that's how
these docs are organised: one heading, one topic. Before splitting, Hugo's template
tags are turned into real text using each release's own version number. Without
that step, the version skew page reads the same in both releases, which is exactly
the place they differ.

**Searching.** Each release is searched on its own, so one can't crowd the other
out of the results. Keyword search catches exact names like `--max-pods`; semantic
search catches meaning. Combined, they found the right page for every question I
wrote, but my questions borrow the docs' own words. Asked the way a user would ("how
long does kubernetes wait before it force kills my app"), search found the right
page only 73–93% of the time (see [Real-user wording](#real-user-wording)).

**Rewriting vague questions.** So when search looks weak (best reranker score under
0.5), a small model (`gpt-oss-20b`) rewrites the question into the docs' terms, the
search runs again, and the two results are merged per release, best score first.
Questions that already search well never reach this step. The cost: a rewritten
search can push a weakly scored original result out of the top 5 (it did once).

**Comparing releases.** This mattered most. Take the kubelet question: 1.27 says it
may trail the API server by two versions, 1.31 says three. My first run often showed
the AI only one of those pages. Now every passage brings its twin, the same section
from the other release, so the AI always sees both. And if an answer still covers
only one release, code reads the other release's `FEATURE STATE` line (alpha, beta,
stable) and adds it, quoted and cited. Nothing in that step is generated, so it
can't be invented.

**Checking each sentence.** A sentence survives only if its quote really is in the
cited passage, and every number and maturity word it states is there too. If the
AI's quote is nearly but not exactly word for word (a dropped word, two lines
joined), it's aligned to the closest real text, but only when at least 90% similar
and stating the same numbers and stages. If it glued two passages together with
"..." or swapped two sentences, the longest piece that is found word for word is
kept. The quote you see is always the documentation's own text. And a sentence may
only name a release (1.27, 1.31) that it cites or that its quoted text mentions, so
a 1.27 passage can't be used to say something about 1.31.

**A second chance, without losing anything.** Sometimes checking throws away a
right answer: the passage the AI saw was cut at 1,000 characters (T-28's answer sat
just past that), or a quote was copied loosely. When checking drops every sentence
about a release, or the AI says "not answerable" about a passage that was cut short,
it asks once more, with the full passages and a list of the quotes that didn't match.
The second answer is merged in, never swapped in: everything the first one kept stays.

**Saying when a feature isn't finished.** Answers about a feature often explained
what it does but not that it's alpha or beta, which is the first thing you need to
know before relying on it. If a cited section is marked alpha, beta or deprecated and
the answer doesn't say so, code adds that line, quoted and cited.

**Never hanging.** `/ask` gives up after 30 seconds (`REQUEST_TIMEOUT_S`) and returns
a normal refusal, so a slow or rate-limited model can't hold a request open. Each
request logs how long search, the AI and the retry took.

**When it refuses.** Three checks, in order:
- *Unknown settings.* A `--flag` or feature gate that appears in neither release is
  refused straight away. It's checked against every term in the docs, not just what
  search happened to find.
- *Nothing relevant.* If the best search score (after any rewrite) is under 0.05, it
  refuses without asking the AI.
- *Nothing verified.* If no drafted sentence can be backed by a quote, the answer
  becomes a refusal that explains what was missing.

**Why the threshold is 0.05, and why it's low.** I set it on the practice set in week
one and haven't changed it. Checked afterwards across all 92 questions that reach
search, using the final scores (after any rewrite):

| Threshold | Answerable questions refused by mistake (of 73) | Unanswerable caught (of 19) |
|---|---|---|
| 0.05 (used) | **0** | 3 |
| 0.2 | 0 | 3 |
| 0.5 | 1 | 4 |

The lowest-scoring answerable question I wrote scored 0.21, but most unanswerable
ones are on-topic and score 0.6–0.99, as high as real answers. No threshold separates
them, so this gate only stops clearly off-topic questions, and the other two checks do
the rest. Keeping it low matters more for vague questions: without the rewrite, 6 of
30 real-user questions scored under 0.05 and would have been refused before the AI
saw them. With the rewrite, all 6 scored above it.

**What I count as a hallucination:** any answer that isn't a refusal and is wrong,
either because it answered something it should have refused, or because it missed a
fact the expected answer requires. The report keeps the two parts separate. A
refusal never counts as a hallucination; it counts as a false refusal, so both kinds
of mistake stay visible.

More detail: [architecture](docs/architecture.md), [evaluation method](docs/evaluation.md),
[decisions](docs/decisions.md).

## Results in detail

Measured on my own laptop: HP Pavilion 14, 12th-gen Intel, 8 GB RAM, no GPU. The AI
model was `gpt-oss-120b` on Groq's free tier. Reproduce with `make ingest && make eval`.

| | Holdout3 (12) | Holdout2 (13) | Holdout (20) | Test (36) | Practice (10) | Post-failure (10) |
|---|---|---|---|---|---|---|
| Used to change code? | One fix (S-06) | One rule | Stage notes | Yes | Yes | Yes |
| Correct answers | **91.7%** (83.3% unseen) | 84.6% | 95.0% | 94.4% | 90.0% | 100% |
| Should refuse, refused | **3 of 3** | 3 of 3 | 5 of 5 | 11 of 11 | 3 of 3 | 3 of 3 |
| Good questions wrongly refused | **0** | 0 | 0 | 0 | 0 | 0 |
| Hallucination rate (all incomplete answers) | 8.3% | 15.4% | 5.0% | 5.6% | 10.0% | 0% |
| Version questions, both releases cited | **2 of 2** | 3 of 3 | 5 of 5 | 9 of 9 | 2 of 2 | 6 of 6 |
| Quotes that exactly match the source | **100%** | 100% | 100% | 100% | 100% | 100% |
| Right page in the top 5 (search only) | **100%** | 100% | 100% | 100% | 100% | 100% |
| Median / p95 latency (final run) | 1.6 / 7.9 s | 1.7 / 7.4 s | 1.6 / 6.4 s | 1.9 / 23.4 s | 1.7 / 8.2 s | 1.6 / 5.8 s |

No answer in any set answered a question it should have refused; every hallucination
counted here is an answer that left out a required fact.

**The question sets.** Test (36) was written before the first run. Practice (10) was
the only set the refusal threshold was set against. Post-failure (10) was written
after run 1's failures and is reported on its own. In week two I froze three
holdouts before changing code: holdout (20) before the retry and quote fixes,
holdout2 (13) before the stage notes, holdout3 (12) before the query rewrite and the
prompt experiment. Claude drafted holdout and holdout2 from the docs; I checked every
expected answer against its source line. For holdout3 I picked and checked every
fact; Claude found candidate pages and drafted most of the wording. Freeze commits:
`3e8ada7`, `ec41e6e`, `8405a71`. See [docs/evaluation.md](docs/evaluation.md).

**How answers are scored.** Automatically, with no AI judge. A question that should be
refused counts as correct only if it's refused with no citations. An answerable one
counts only if the answer contains the expected facts, and for version questions,
names and cites both releases.

**Speed.** Latency is from the final run. Most AI replies there were replayed from the
cache, so the median (1.6–1.9 s) is mostly search and reranking on the CPU. The slow
tail is real cost, though: a question about to be refused gets a second look, which
is one or two more AI calls, and on Groq's free tier those wait for the per-minute
token limit. That's why test, with 11 questions it should refuse, has a 23-second p95.
`/ask` gives up after 30 seconds and returns a refusal, so in the service a second
look that runs past that is cut short.

**Getting my exact numbers.** The AI's replies from my runs are saved in
`eval/.llm_cache/`, so `make eval` replays them and reproduces every number above
exactly, with no API key needed. Search, checking and scoring still run live on your
machine. Delete that folder to run fresh with your own key, and expect small
differences, because the AI model isn't perfectly deterministic.

### Being upfront about every run

| | Holdout3 | Holdout2 | Holdout | Test |
|---|---|---|---|---|
| Week one, run 1 / 2 / 3 | – | – | – | 63.9% / 75.0% / 86.1% |
| Week two, after clean-up (same behaviour) | – | – | 70.0% | 86.1% |
| After retry and quote fixes | – | 69.2% | 80.0% | 94.4% |
| After stage notes | – | 84.6% | 95.0% | 94.4% |
| After the release-name rule | 83.3% | 84.6% | 95.0% | 94.4% |
| After the query rewrite (live run) | **83.3%** | 84.6% | 95.0% | 94.4% |
| Prompt experiment (not merged) | 75.0% | 92.3% | 95.0% | 91.7% |
| After the stage-line fix (from S-06) | **91.7%** | 84.6% | 95.0% | 94.4% |
| After the second look before refusing | 91.7% | 84.6% | 95.0% | 94.4% |

- **Week one:** run 1 to 2 changed the design after reading traces (twin passages
  from both releases); run 2 to 3 changed only the checking, after an outside review.
- **Retry and quote fixes** came from test and practice failures only.
- **Stage notes** came from reading holdout misses, so I froze holdout2 first: its
  69.2% → 84.6% is the honest measure of that fix.
- **The query rewrite** was built on 15 real-user questions and measured on 15 frozen
  first. In the live run it fired on 9 questions (2 answerable, 7 unanswerable) and
  changed no result: both answerable ones stayed right, all 7 stayed refused.
- **The prompt experiment** asked the AI to name exact flags and limits and to say
  only what each quote says. It fixed D-10, G-05 and G-10 but broke T-27 (now wrongly
  refused), G-07 and S-01, and lowered holdout3. My rule was "no regressions or it
  doesn't ship", so it lives on the `prompt-v2` branch, unmerged, with its report.
- **The stage-line fix** came from holdout3's one wrong refusal (S-06). It triggers on
  S-06 alone across all 101 questions, so holdout3's unseen score stays 83.3%.
- **The second look** came from the real-user sets, built on paraphrase and judged
  on paraphrase2 (frozen first): 40.0% → 73.3% there, nothing else changed.
- **Nothing that passed before failed after** any merged change.

Reports for each step are in `eval/` (`eval_report_*.json`).

### The NLI experiment, and why it's gone

In week one the NLI model was a second checker on every sentence. Replaying the same
AI replies with it on and off, it took test accuracy from 86.1% down to 77.8% and
refused 24% of good questions instead of 8%, without stopping a single wrong
answer. I switched it off then and removed it from the code in week two; the NLI-on
report is kept as `eval/eval_report_run3_nli_on.json`. G-05 below is the kind of
miss it was meant to catch, so a better support check is on the next-steps list.

**Search on its own** (`make recall`): on my questions, keyword search alone and
semantic search alone each found 96% of the right pages; combined, 100%. The
reranker added nothing there. On real-user wording it did help (below), and its score
drives the rewrite and the "nothing relevant" check. My first reranker took 18.8
seconds per search on this laptop, so I switched to a smaller one (1.2 seconds).

### Real-user wording

My questions reuse the docs' vocabulary, which makes search look better than it is.
So I rewrote 30 answerable questions the way a user would type them, with the same
answers and source pages: 15 to build the rewrite step (paraphrase), 15 frozen before
building it (paraphrase2). Right page in the top 5, search only:

| | Original wording | User wording | User wording + rewrite |
|---|---|---|---|
| Keyword only | 93% / 100% | 47% / 73% | – |
| Semantic only | 100% / 93% | 67% / 93% | – |
| Combined | 100% / 100% | 67% / 87% | – |
| Combined + reranker | 100% / 100% | 73% / 93% | **73% / 100%** |
| Under the refusal threshold | 0 / 0 | 3 / 3 | **0 / 0** |

(paraphrase / paraphrase2.) Recall barely moved, but every vague question that would
have been refused before reaching the AI now gets an answer attempt.

End to end, answers were much worse than search suggested. Most wrong refusals had
the right page but the wrong sections of it in front of the AI, so it rightly said
"the excerpts don't say". A second look before refusing (search again in the docs'
terms, show 5 passages per release instead of 3) fixed most of them:

| Answers, user wording | paraphrase (built on) | paraphrase2 (frozen first) |
|---|---|---|
| Correct, before the second look | 53.3% | 40.0% |
| Correct, after | 60.0% | **73.3%** |
| Good questions wrongly refused, after | 4 of 15 | 2 of 15 |

It only runs for questions about to be refused, so no answer that passed could
change, and none did: the other six sets are identical, and all 28 questions that
should be refused still are. Fifteen questions per set is small: one question is
7 points.

### Is a confident answer more often right?

No. Pooling every answered question and splitting by top reranker score, the lowest
third was 91.7% correct, the middle 95.8%, the highest 84.0%. The score measures
whether search found relevant text, which it nearly always does on my questions,
while the remaining mistakes are answers that leave out a detail. So "most confidently
wrong" below means "highest score among the wrong answers", not a calibrated signal.

### The three answers it gets most confidently wrong

1. **T-35, encryption at rest.** Correct and quoted for both releases, but it doesn't
   name `--encryption-provider-config`, which the expected answer requires.
2. **S-09, sharing process namespaces (unseen).** It explains what sharing does but
   never names the `shareProcessNamespace` field, which is the whole answer.
3. **T-36, pinning a Pod to a node.** Right in substance (label the node, use
   `nodeSelector`), but it doesn't say `kubectl label`. I left my expected answer as it
   was rather than change it after seeing the result.

The rest are the same kind (D-10, H-15, G-10), plus two worth naming. **S-06** was
the only wrong refusal: search found four sections of the Memory Manager page but not
its intro, where the "beta" stage line sits, so the AI rightly said the excerpts don't
give its maturity. Maturity questions now always see their page's stage line; that
fixed S-06 and changed nothing else. **G-05** used to cite a 1.27 passage for a claim
about 1.31; the release-name rule now drops that sentence, and the answer is still
missing "beta". Search found the right page every time, so every remaining mistake
comes from the answer step.

## Features

Everything the brief asks for, plus:
- Combined keyword and semantic search, measured mode by mode
- A reranker, measured on both doc-style and user-style questions
- A query rewrite for vague questions, measured on a set frozen before it was built
- A `version` option to search only one release
- Three frozen holdout sets and two real-user sets, with before-and-after numbers for each change
- A web page where every citation opens its source passage
- GitHub Actions running lint, type checks and tests on every push

**Reliability.** `/readyz` reports whether the index and models actually loaded, and
the Docker health check uses it. If the main AI model keeps failing, the service
retries once with a smaller fallback model (`LLM_FALLBACK_MODEL`; switched off during
`make eval`, so the numbers come from one model). `/ask` returns a refusal after 30
seconds instead of hanging. Each request writes one log line with its outcome and the
time each step took.

Every request gets a proper response, never a crash: an empty question, 4,000
characters, another language, broken JSON or the AI being unavailable all return the
normal format. Rebuilding the index gives identical files every time.

## Known issues

- **Vague wording is harder.** On user-style questions, search finds the right page
  73–93% of the time against 100% for mine, and the unseen set still has 2 of 15 good
  questions wrongly refused. The rewrite and the second look help, but can't fix a
  search that never finds the page.
- **Refusals are slower.** The second look costs one or two more AI calls on every
  question it refuses; on the free tier that's the slow tail in the latency row.
- **Some answers are correct but incomplete.** They leave out a flag, field or second
  limit (T-35, T-36, S-09, D-10, H-15). A prompt change fixed some and broke others.
- **A sentence can say more than its quote.** Numbers, maturity words and release
  names are checked, but not every other detail.
- **Absence lines have no citation.** "Search found no passage about this in the 1.27
  documentation." carries no `[chunk_id]`, because there's no passage to quote for
  something missing. Code writes that sentence; the AI only signals which release had
  nothing, so no uncited AI text reaches the answer.
- **Recall@5 is measured per page, not per section.** S-06 found the right page but
  not the section with its stage line; a page-level number hid that until holdout3.
- **A few holdout unanswerables are plainly off-topic** (cloud pricing, k9s, Argo CD).
  The brief asks for genuinely unanswerable ones; the 8 in the test set are on-topic
  (top search scores 0.6–0.99), but these later ones are easier than they should be.
- **Scoring is keyword-based.** It's reproducible, but stricter than a human reader
  (G-10's "1 billion").
- **Example files aren't included.** Some task pages point to YAML files I didn't
  ingest.
- **Free-tier limits.** Groq allows about one full live run per day, which is one
  reason the recorded replies are included. A fresh run needs both models
  (`gpt-oss-120b` and, for the rewrite, `gpt-oss-20b`).

## Next steps

1. **Answer-level test on real-user wording.** The rewrite is measured at the search
   step; running the 30 user-style questions end to end is the next measurement.
2. **A narrower prompt change.** Keep "name the exact flag or limit", drop the rule
   that made the AI over-cautious, and measure again with the same no-regression rule
   on a fresh holdout.
3. **A sentence-level support check** that doesn't refuse good answers the way NLI did.

## What I left out

- **An AI judge for scoring.** Keyword checks are stricter, but anyone can reproduce
  my numbers exactly.
- **The rest of the docs site.** Two bounded sections were enough to find real
  disagreements between releases.
- **A polished front end.** The page is one HTML file; my time went into making the
  answers right.

How I used AI on this project: [AI_USAGE.md](AI_USAGE.md).
