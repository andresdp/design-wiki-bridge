# Reproducing the results

The study compares three ways of finding repository evidence on Flask 3.1.2 and Requests 2.32.5: vector code search (A), wiki-guided retrieval (B) and both (C). The findings are in [`results/2026-11-23-test-set-results.md`](results/2026-11-23-test-set-results.md) and the statistical tests in [`results/2026-11-23-statistical-tests.md`](results/2026-11-23-statistical-tests.md). This page explains what is published and how to check or rerun each step.

There are three levels, from cheapest to most complete:

| Level | What you get | Needs |
|---|---|---|
| 1. Recompute the statistics and figures | Every number and figure in the results documents, from the published scores | Python only; no API keys; about a minute |
| 2. Rerun the experiment | New traces and reports for all three conditions, with the same questions, wiki snapshots and recorded Web captures | OpenAI API key, the two pinned checkouts, your own copies of the three Flask books |
| 3. Regenerate the wikis | New wiki snapshots | OpenWiki 0.9.0; results will differ (generation is not deterministic) |

## What is published

| Path | Content |
|---|---|
| `data/questions/test/` | The frozen test sets (Flask 30, Requests 20 questions), with SHA-256 files. `data/questions/dev/` has the development set used for the pilot. |
| `data/questions/selections/`, `drafts/` | SWE-QA selection seeds, exclusions and annotation drafts (provenance of each question) |
| `configs/manifests/` | One manifest per repository and condition: models, prompts, budgets, index and snapshot IDs |
| `configs/repos.yaml` | Repository URLs, tags and commit SHAs; the SWE-QA dataset revision |
| `configs/pdfs/flask.yaml` | The Flask book corpus: editions and SHA-256 of each file |
| `configs/wikis/`, `artifacts/wikis/` | The two wiki snapshots used in the runs (OpenWiki 0.9.0 output, with its manifest and content hash) |
| `artifacts/tavily/tavily-flask-v3/`, `tavily-requests-v2/` | The recorded Web search requests and responses that the test runs replay |
| `src/dwb/prompt_files/` | Generator, sufficiency and judge prompts (their hashes are in the manifests) |
| `configs/eval.yaml` | Evaluation settings, including the pinned judge model |
| `runs/<repo>-<cond>-test-001/` | Each test run's resolved manifest and run summary |
| `reports/<repo>-test-{AB,AC,BC}/` | The evaluation reports: per-question scores (`per_question.csv`), paired differences (`paired.csv`, `paired_summary.csv`), cost, Web gate, DeepEval diagnostics, the evaluator configuration, and every judge verdict with its rationale (`judge_log.jsonl`) |
| `docs/results/stats/` | Output of the statistical tests (CSV and JSON) |
| `docs/results/figures/` | The result figures (PDF and PNG) |

**Not published:**
- **Full run traces** (`runs/*/traces.jsonl`). They quote the retrieved book pages, which are copyrighted.
- **The three Flask books.** Obtain your own copies; `configs/pdfs/flask.yaml` lists the editions.
- **Repository checkouts, the SWE-QA files and the vector indexes.** All of these can be rebuilt (below).

The Web captures are search results as returned by the Tavily API: short excerpts of public pages (IETF RFCs, W3C, MDN Web Docs, blogs and others). Each capture records its source URL and capture date. They are included only so the runs can be replayed; the excerpts remain under their owners' copyright and licenses (for example, MDN content is © Mozilla contributors, CC BY-SA 2.5).

## Installation

```sh
git clone https://github.com/andresdp/design-wiki-bridge.git
cd design-wiki-bridge
python3.11 -m venv .venv && source .venv/bin/activate   # Python 3.11 or later
pip install -e '.[analysis]'
```

Check the installation with the offline test suite: `pytest`.

## Level 1: recompute the statistics and figures

```sh
python scripts/paired_stats.py --reports reports --out docs/results/stats
python scripts/result_figures.py                   # writes docs/results/figures/
git status docs/results                            # no changes: the output is byte-identical
```

`paired_stats.py` pairs the conditions per question over the primary questions (those that need code evidence) and computes mean differences, bootstrap confidence intervals, sign, Wilcoxon and permutation tests, and rank-biserial effect sizes, with fixed seeds. [`results/2026-11-23-statistical-tests.md`](results/2026-11-23-statistical-tests.md) explains each test. The per-question scores behind every table are in `reports/*/per_question.csv`.

## Level 2: rerun the experiment

1. **API keys.** Put `OPENAI_API_KEY` in a `.env` file in the repository folder. A Tavily key is not needed: the runs replay the recorded Web captures.

2. **Pinned checkouts.** For each repository in `configs/repos.yaml`:

   ```sh
   git init -q artifacts/checkouts/flask-3.1.2
   git -C artifacts/checkouts/flask-3.1.2 fetch --depth 1 https://github.com/pallets/flask.git 2c1b30d0503cfb064f1cb252e6614a06915a362a
   git -C artifacts/checkouts/flask-3.1.2 checkout --detach FETCH_HEAD

   git init -q artifacts/checkouts/requests-v2.32.5
   git -C artifacts/checkouts/requests-v2.32.5 fetch --depth 1 https://github.com/psf/requests.git b25c87d7cb8d6a18a37fa12442b5f883f9e41741
   git -C artifacts/checkouts/requests-v2.32.5 checkout --detach FETCH_HEAD
   ```

3. **Books (Flask only).** Save the three books under the paths in `configs/pdfs/flask.yaml`. The PDF index ID hashes the file contents, so only byte-identical files reproduce `pdf-flask-books-v1-5b41dac5d845`. With other copies, put the new ID printed in step 4 in `configs/manifests/flask-*.yaml` (`indexes.pdf_index_id`); the questions cite book pages, so a different printing can also shift page numbers and lower PDF recall.

4. **Indexes.**

   ```sh
   dwb index code flask
   dwb index code requests
   dwb index pdf configs/pdfs/flask.yaml
   dwb status                     # every source should be ready
   ```

   Each command prints the index ID. If it differs from the one in the manifests, update the manifests.

5. **Check, run and evaluate.**

   ```sh
   dwb experiment check configs/manifests/flask-A.yaml configs/manifests/flask-B.yaml
   for c in A B C; do dwb experiment run configs/manifests/flask-$c.yaml --web-mode replay; done
   dwb experiment evaluate runs/flask-A-test-001 runs/flask-B-test-001 --out reports/flask-test-AB
   dwb experiment evaluate runs/flask-A-test-001 runs/flask-C-test-001 --out reports/flask-test-AC
   dwb experiment evaluate runs/flask-B-test-001 runs/flask-C-test-001 --out reports/flask-test-BC
   ```

   Repeat for `requests`. Runs that stop (for example on an exhausted API account) continue with `--resume`. Add `--deepeval` to `evaluate` for the secondary DeepEval diagnostics. Move the published `runs/*-test-001/` and `reports/*-test-*/` folders aside first, or `run` will refuse to overwrite them. Then repeat level 1 on the new reports.

Conditions B and C restore the committed wiki snapshot into the checkout and verify its content hash before each run.

**What will differ.** Expect small differences, not identical numbers:
- The generator and reranker are `gpt-5.6-luna`, which is not a dated snapshot. If the provider updates it, answers change. The judge (`gpt-5.5-2026-04-23`) and the DeepEval model are dated.
- Each condition was run once at temperature 0. Model outputs still vary between calls.
- Embeddings are recomputed when the code index is rebuilt.

## Level 3: regenerate the wikis

Install OpenWiki 0.9.0 (`npm install -g openwiki@0.9.0`), generate a wiki in each checkout, and register it with `dwb wiki snapshot <repo> --provider openai --model <model> --effort medium --elapsed-s <seconds>`. This creates a new snapshot ID; put it in the B and C manifests. OpenWiki's output is not deterministic, so wiki coverage, and therefore the B and C results, will change. The published snapshots are the ones used in the reported runs.

The guide for every command is [`usage.md`](usage.md). The benchmark protocol is [`benchmark-and-evaluation.md`](benchmark-and-evaluation.md).
