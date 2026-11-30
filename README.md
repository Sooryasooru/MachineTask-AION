# Kubernetes docs assistant (1.27 vs 1.31)

An assistant that answers Kubernetes questions using only the official documentation
from two releases. Every claim carries a quote that is checked, word for word, against
its source passage. If the docs don't cover something, it says so instead of guessing.
When the two releases disagree, it shows both.

## Results at a glance

On all 101 questions in the six main sets:

| | Result |
|---|---|
| Correct answers | **94 of 101 (93.1%)** |
| Questions it should refuse, refused | **28 of 28** |
| Good questions wrongly refused | **0** |
| Version questions answered with both releases cited | **27 of 27** |
| Quotes that match their source exactly | **141 of 141** |
| Answered when it should have refused | **0**: all 7 misses are answers that leave out a required detail |

The most honest single number is **holdout3**: 12 questions whose facts I picked and
checked myself, frozen before the last round of changes. It scored **83.3% unseen**.
It exposed one bug (S-06), and after that fix it scores 91.7%.

The weak spot is wording. On 15 questions phrased the way users type, frozen before
the fix for them was written, it scores **73.3%** and wrongly refuses 2 of 15 (see
[Real-user wording](#real-user-wording)).

## How an answer is made

```mermaid
flowchart TD
    Q["Question"] --> G{"Empty, not English, or names a flag<br/>or feature gate that exists in neither release?"}
    G -->|yes| X1["Refuse, and say why"]
    G -->|no| S["Search 1.27 and 1.31 separately<br/>keyword + semantic, fused, then reranked"]
    S --> RW{"Best score under 0.5?"}
    RW -->|yes| RQ["Small model rewrites the question in the docs' terms,<br/>search again, merge per release"]
    RW -->|no| W
    RQ --> W{"Best score under 0.05?"}
    W -->|yes| X2["Refuse: the docs don't cover this"]
    W -->|no| C["Context: 3 passages per release, each with its twin<br/>from the other release, plus the page's stage line<br/>for maturity questions"]
    C --> D["The AI drafts sentences, each with a quote"]
    D --> V["Code checks every sentence: quote really in the passage?<br/>numbers, alpha/beta/stable and release names match?"]
    V --> R{"A whole release dropped,<br/>or a passage was cut short?"}
    R -->|yes| Y["Ask once more with full passages;<br/>merge in only what was missing"]
    R -->|no| K
    Y --> K{"Any sentence left?"}
    K -->|no| L["Second look: search in the docs' terms,<br/>5 passages per release, ask again"]
    L --> K2{"Any sentence left?"}
    K2 -->|no| X3["Refuse, and say what's missing"]
    K2 -->|yes| F
    K -->|yes| F["Code adds: stage notes (quoted),<br/>'no passage found' lines, 1.27 / 1.31 markers"]
    F --> A["Answer"]
```

The key idea: **the AI writes a draft, but plain code decides what you see.** Every
quote in an answer is an exact copy of the documentation, and the lines the code adds
are either quoted from the docs or fixed sentences, never generated text.

## Run it

**With Docker** (one command, from the project folder):

```bash
LLM_API_KEY=your-groq-key docker compose up --build
```

The first build takes 10–20 minutes, because it builds the search index inside the
image. Then open **http://localhost:8080**. A free key comes from console.groq.com; it
can also go in a `.env` file.

**Without Docker** (Python 3.12):

```bash
python3.12 -m venv .venv && source .venv/bin/activate
pip install torch==2.15.0 --index-url https://download.pytorch.org/whl/cpu
make setup
cp .env.example .env      # add your key to LLM_API_KEY
make ingest               # builds the search index (~10 min on a laptop CPU)
make serve                # http://localhost:8080
```

The API:

```bash
curl -s localhost:8080/ask -H 'content-type: application/json' \
  -d '{"question": "How many minor versions may the kubelet lag behind kube-apiserver?"}'
```

Add `"version": "1.27"` or `"1.31"` to search one release only. The response is
`answer`, `refused`, `citations` (`doc_id`, `chunk_id`, `version`, `quote`),
`retrieved_chunk_ids` and `latency_ms`, for answers, refusals and errors alike.

| Command | What it does |
|---|---|
| `make eval` | Runs all eight question sets and writes `eval_report.json` and `eval/traces_*.jsonl` |
| `make recall` | Measures search on its own, mode by mode, into `eval/retrieval_ablation.json` |
| `make smoke` | Runs the brief's edge cases against a running server |
| `make check` | Lint, type checks and the 90 tests (also runs in GitHub Actions on every push) |

All settings are environment variables (`.env.example`), and dependencies are pinned
to the versions these numbers were measured with.

**The web page.** Each claim has a bar in its release's colour and a 1.27 or 1.31
marker. Clicking a marker opens the source passage with the quoted words highlighted,
and arrow keys step through the quotes. "Passages searched" lists everything search
found, grouped by release, with the cited ones marked.

## The documents

From `github.com/kubernetes/website`, fetched 2026-11-25:

| Release | Branch | Commit | Pages |
|---|---|---|---|
| 1.27 | `release-1.27` | `f173f35` | 335 |
| 1.31 | `release-1.31` | `11f92a0` | 357 |

I took `content/en/docs/concepts/`, `content/en/docs/tasks/` and
`content/en/releases/version-skew-policy.md` from each branch. For 1.31 I also read the feature-gate files, but only to look up whether a
feature is alpha, beta or stable; they aren't indexed as pages. The corpus is committed
in `corpus/`, `corpus/MANIFEST.json` records the full commit hashes, and `make fetch`
pulls the same paths again.

## Design decisions

- **Split at headings.** These docs use one heading per topic. Hugo template tags are
  rendered with each release's own version number first; without that, the version
  skew page reads the same in both releases, which is exactly where they differ.
- **Search each release separately**, so one can't crowd the other out. Keyword search
  (BM25) catches exact names like `--max-pods`, semantic search (`bge-small`) catches
  meaning; they're fused with reciprocal rank fusion and reranked by a small
  cross-encoder (`ms-marco-MiniLM`). The first reranker took 18.8 s per search on this
  laptop; this one takes 1.2 s.
- **Twins for comparison.** Every passage brings the same section from the other
  release, so the AI always sees both sides of a version difference. This took test
  accuracy from 63.9% to 75.0% in week one.
- **Check, don't trust.** A sentence survives only if its quote is in the cited passage
  and every number, maturity word and release name it states is backed. A quote that is
  nearly exact (≥90% similar, same numbers) is aligned to the real text. If the AI glued
  two pieces together, the longest piece of at least 6 words that matches is kept.
- **One merged retry.** If checking drops a whole release, or the AI says "not
  answerable" about a passage that was cut short, it asks once more with the full
  passages. The second draft is merged in, never swapped in.
- **Code-written lines.** If a cited section is alpha, beta or deprecated and the answer
  doesn't say so, code adds the stage line, quoted and cited. If a release has nothing
  on the question, code writes "Search found no passage about this in the X
  documentation."
- **Rewrite only when search is weak** (best score under 0.5), using `gpt-oss-20b`.
  Questions that search well never pay for it.
- **Second look before refusing.** A question about to be refused gets one more
  search in the docs' terms with 5 passages per release. It can only turn a refusal
  into an answer, never change an answer.
- **Never hang.** `/ask` returns a refusal after 30 s (`REQUEST_TIMEOUT_S`). `/readyz`
  reports whether the index and models loaded, and Docker's health check uses it. If
  the main model keeps failing, one fallback model is tried (switched off in `make eval`,
  so the numbers come from one model). Each request logs its outcome and the time
  each step took.

**Three ways it refuses:**
1. **An unknown setting.** A flag or feature gate that appears in neither release is
   refused before search.
2. **Nothing relevant.** The best search score is under 0.05.
3. **Nothing verified.** No drafted sentence survives checking, even after the
   second look.

**Why the threshold is 0.05.** I set it on the practice set in week one and haven't
changed it. Checked afterwards on the 92 questions that reach search:

| Threshold | Answerable wrongly refused (of 73) | Unanswerable caught (of 19) |
|---|---|---|
| **0.05 (used)** | **0** | 3 |
| 0.2 | 0 | 3 |
| 0.5 | 1 | 4 |

Most unanswerable questions are on-topic and score 0.6–0.99, as high as real answers,
so no threshold separates them. This gate only stops clearly off-topic questions; the
checking does the rest. Keeping it low matters for vague wording: without the rewrite,
6 of the 30 user-style questions scored under 0.05. With it, none did.

**What counts as a hallucination:** a non-refused answer that is wrong, either because
it should have been refused or because it misses a required fact. The report keeps
these two parts separate. A wrong refusal is counted as a false refusal instead, so
both kinds of mistake stay visible.

More detail: [architecture](docs/architecture.md), [evaluation method](docs/evaluation.md),
[decisions](docs/decisions.md).

## Results in detail

Measured on an HP Pavilion 14 laptop (12th-gen Intel, 12 threads, 8 GB RAM, no GPU),
with `gpt-oss-120b` on Groq's free tier. `make eval` reproduces every number here (see
[Reproducing](#reproducing-the-numbers)).

| | Holdout3 | Holdout2 | Holdout | Test | Practice | Post-failure | Paraphrase | Paraphrase2 |
|---|---|---|---|---|---|---|---|---|
| Questions | 12 | 13 | 20 | 36 | 10 | 10 | 15 | 15 |
| Used to change code? | one fix (S-06) | one rule | stage notes | yes | yes | yes | yes | **no, frozen** |
| Correct | **91.7%** (83.3% unseen) | 84.6% | 95.0% | 94.4% | 90.0% | 100% | 60.0% | **73.3%** |
| Should refuse, refused | 3/3 | 3/3 | 5/5 | 11/11 | 3/3 | 3/3 | – | – |
| Good questions wrongly refused | 0 | 0 | 0 | 0 | 0 | 0 | 4/15 | 2/15 |
| Hallucination rate | 8.3% | 15.4% | 5.0% | 5.6% | 10.0% | 0% | 13.3% | 13.3% |
| Version questions, both releases cited | 2/2 | 3/3 | 5/5 | 9/9 | 2/2 | 6/6 | 5/7 | 3/5 |
| Quotes exactly in the source | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 100% |
| Right page in the top 5 (before any rewrite) | 100% | 100% | 100% | 100% | 100% | 100% | 73.3% | 93.3% |
| Median / p95 latency (s) | 1.6 / 7.9 | 1.7 / 7.4 | 1.6 / 6.4 | 1.9 / 23.4 | 1.7 / 8.2 | 1.6 / 5.8 | 3.2 / 23.9 | 4.0 / 40.2 |

Every hallucination counted here is an answer that left out a required fact. None
answered a question it should have refused.

**The question sets.** Test was written before the first run. Practice is the only set
the threshold was set on. Post-failure was written after run 1's failures. In week two
I froze each new set in git before changing code:

| Set | Frozen at | Frozen before |
|---|---|---|
| Holdout | `3e8ada7` | the retry and quote fixes |
| Holdout2 | `ec41e6e` | the stage notes |
| Holdout3 | `8405a71` | the query rewrite and the prompt experiment |
| Paraphrase2 | – | the query rewrite and the second look |

Claude drafted holdout and holdout2 from the docs, and I checked every expected answer
against its source line. For holdout3 I picked and checked every fact.

**Scoring** is automatic keyword matching, with no AI judge. A question that should be
refused counts only if it's refused with no citations. An answerable one counts only if
the answer contains every required term; for version questions, it must also name and
cite both releases.

**Speed.** The median (1.6–1.9 s on the main sets) is mostly CPU search and reranking,
because most AI replies in the final run were replayed from the cache (48 live, 163
replayed). The slow tail is real: a question about to be refused gets a second look,
which is one or two more AI calls, and on the free tier those wait for the per-minute
token limit. Paraphrase2's 40.2 s p95 is longer than the service allows: the eval
calls the pipeline directly, while `/ask` would have returned a refusal at 30 s.

### Every change, measured

```mermaid
flowchart LR
    W1["Week one<br/>test 64% → 75% → 86%"] --> C["Clean-up<br/>same scores"]
    C --> F1["Retry and quote fixes,<br/>stage notes<br/>holdout 70 → 95%<br/>holdout2 69 → 85%"]
    F1 --> RW["Query rewrite<br/>no change on the main sets"]
    RW --> P["Prompt change<br/>fixed 3, broke 3<br/>not merged"]
    P --> S["Stage-line fix<br/>holdout3 83 → 92%"]
    S --> L["Second look<br/>user-style 40 → 73%"]
```

| | Holdout3 | Holdout2 | Holdout | Test |
|---|---|---|---|---|
| First try, runs 1 / 2 / 3 | – | – | – | 63.9 / 75.0 / 86.1% |
| Second try, after clean-up | – | – | 70.0% | 86.1% |
| After the retry and quote fixes | – | 69.2% | 80.0% | 94.4% |
| After the stage notes | – | 84.6% | 95.0% | 94.4% |
| After the release-name rule | 83.3% | 84.6% | 95.0% | 94.4% |
| After the query rewrite (live run) | **83.3%** | 84.6% | 95.0% | 94.4% |
| Prompt experiment (**not merged**) | 75.0% | 92.3% | 95.0% | 91.7% |
| After the stage-line fix (from S-06) | **91.7%** | 84.6% | 95.0% | 94.4% |
| After the second look | 91.7% | 84.6% | 95.0% | 94.4% |

- **My rule: no regressions, or it doesn't ship.** Nothing that passed before failed
  after any merged change.
- **The prompt experiment** asked the AI to name exact flags and limits. It fixed D-10,
  G-05 and G-10 but broke T-27 (now wrongly refused), G-07 and S-01, so it lives,
  unmerged, on the `prompt-v2` branch with its report.
- **The stage-line fix** triggers on S-06 alone across all 101 questions.
- **NLI checker: measured, then removed.** In week one an NLI model double-checked every
  sentence. It took test accuracy from 86.1% to 77.8% and refused 24% of good
  questions instead of 8%, without stopping a single wrong answer. Its report is kept
  as `eval/eval_report_run3_nli_on.json`.

The report for each step is in `eval/eval_report_*.json`.

### Real-user wording

My questions borrow the docs' own words, which flatters search. So I rewrote 30
answerable questions the way a user would type them, with the same answers: 15 to
build fixes on (paraphrase), 15 frozen before building them (paraphrase2). Right page in
the top 5, search only (`make recall`), paraphrase / paraphrase2:

| | Original wording | User wording | User wording + rewrite |
|---|---|---|---|
| Keyword only | 93 / 100% | 47 / 73% | – |
| Semantic only | 100 / 93% | 67 / 93% | – |
| Combined | 100 / 100% | 67 / 87% | – |
| Combined + reranker | 100 / 100% | 73 / 93% | **73 / 100%** |
| Under the refusal threshold | 0 / 0 | 3 / 3 | **0 / 0** |

End to end it was worse than search suggested. Most wrong refusals had the right page
but the wrong sections of it in front of the AI, so it rightly said "the excerpts
don't say". The second look fixed most of them:

| Answers, user wording | Paraphrase (built on) | Paraphrase2 (frozen) |
|---|---|---|
| Correct before the second look | 53.3% | 40.0% |
| Correct after | 60.0% | **73.3%** |
| Good questions wrongly refused, after | 4 of 15 | 2 of 15 |

It fixed 6 questions and broke none. The six main sets are unchanged, and all 28
questions that should be refused still are. With only 15 questions per set, one
question is worth about 7 points.

### Is a confident answer more often right?

No. Splitting all 97 answered questions into thirds by top reranker score, the lowest
third was 84.4% correct, the middle third 93.8% and the highest 87.9%. The score
measures whether search found relevant text, which it nearly always does, while the
remaining mistakes are answers that leave out a detail. So "most confidently wrong"
below means the highest-scoring wrong answers, not a calibrated signal.

### The three answers it gets most confidently wrong

1. **T-35, encryption at rest.** It's correct and quoted for both releases, but it
   doesn't name `--encryption-provider-config`, which the expected answer requires.
2. **S-09, sharing process namespaces (unseen).** It explains what sharing does but
   never names the `shareProcessNamespace` field, which is the whole answer.
3. **T-36, pinning a Pod to a node.** It's right in substance (label the node, then use
   `nodeSelector`), but it doesn't say `kubectl label`. I left the expected answer as
   it was rather than change it after seeing the result.

The other misses are the same kind: D-10, H-15 and G-10. On the main sets, search
found the right page for every question, so every remaining mistake comes from the
answer step.

### Reproducing the numbers

The AI replies from my runs are saved in `eval/.llm_cache/`, so `make eval` replays
them and reproduces every number above exactly, with no API key. Search, checking and
scoring still run live. Delete that folder to run fresh with your own key; expect small
differences, because the model isn't fully deterministic.

## Known issues

- **Vague wording is the main weakness.** On frozen user-style questions it scores
  73.3% and wrongly refuses 2 of 15. The rewrite and second look can't fix a search
  that never finds the page.
- **Refusals are slow on the free tier.** The second look adds one or two AI calls;
  that's the p95 tail.
- **Some answers are correct but incomplete:** they miss a flag, field or second limit
  (T-35, T-36, S-09, D-10, H-15).
- **A sentence can say more than its quote.** Numbers, maturity words and release names
  are checked, but not every other detail.
- **"No passage found" lines carry no citation**, because there's nothing to quote for
  an absence. Code writes them; the AI only signals which release had nothing.
- **Recall is measured per page, not per section.** S-06 had the right page but not the
  section with its stage line, and the page-level number hid that.
- **A few holdout unanswerables are off-topic** (cloud pricing, k9s, Argo CD), which
  makes them easier than the on-topic ones in the test set.
- **Keyword scoring is stricter than a human reader** (G-10's "1 billion"), but anyone
  can reproduce it.
- **Example YAML files aren't ingested**, so answers that live only in them can't be
  given.
- **Free-tier limits:** about one full live run per day, which is one reason the
  recorded replies are included.

## Next steps

1. **A narrower prompt change.** Keep "name the exact flag or limit", drop the rule that
   made the AI over-cautious, and judge it on a fresh frozen set with the same
   no-regression rule.
2. **A sentence-level support check** that doesn't refuse good answers the way NLI did.
3. **Section-level recall**, so a miss like S-06 shows up in the search numbers.
4. **More user-style questions.** At 15 per set, one question moves the score 7 points.

## Left out on purpose

- **An AI judge for scoring.** Keyword checks are stricter, but exactly reproducible.
- **The rest of the docs site.** Two sections per release were enough to find real
  disagreements between releases.

## Repository map

| Path | What's there |
|---|---|
| `app/` | FastAPI service (`main.py`), settings, response schema, the web page |
| `rag/` | chunker, ingest, retriever, rewrite, pipeline, validator, refusal gates, LLM client |
| `eval/` | question sets, `run_eval.py`, `retrieval_eval.py`, reports, traces, replay cache |
| `tests/` | 90 tests: chunking, search, checking, gates, retry, second look, API |
| `docs/` | architecture, evaluation method, decisions |
| `corpus/` | the two releases' docs, as fetched |

How I used AI on this project: [AI_USAGE.md](AI_USAGE.md).
