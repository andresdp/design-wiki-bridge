<p align="center">
  <img src="docs/assets/icon.svg" alt="design-wiki-bridge icon" width="128">
</p>

# Design Wiki Bridge

> **Status:** complete. The three retrieval conditions were run on frozen test sets for Flask and Requests (2026-11-23). Findings: [`docs/results/2026-11-23-test-set-results.md`](docs/results/2026-11-23-test-set-results.md). To check or rerun them: [`docs/reproducing.md`](docs/reproducing.md).

Cross-source question answering over software projects with verifiable citations. The system uses a generated repository wiki ([LangChain OpenWiki](https://github.com/langchain-ai/openwiki)) only as a map for finding the original code and test evidence. Answers then combine that evidence with external specifications (PDFs, Web pages) and cite each claim to an original source span.

This repository holds the research code, benchmark and results of a study that extends an earlier conference version of this system (a hybrid RAG over a repository, PDFs and the Web) with wiki-guided retrieval and a controlled, paired evaluation. It also packages the pipeline as `dwb`, a command-line tool for asking cited questions about any git repository. The study design is in [`docs/study-design.md`](docs/study-design.md).

## Research questions

1. **Evidence retrieval:** does OpenWiki guidance improve recall of original evidence for repository and cross-source questions?
2. **Answer quality:** does it improve required-claim correctness and the support and coverage of citations?
3. **Efficiency:** what does it cost per query (context tokens, latency, model usage), and what does generating the wiki cost up front?

## Approach

A LangGraph `StateGraph` with deterministic routing normalizes the question and fans out to the sources the item allows. It merges and deduplicates candidates, optionally adds Web evidence, reranks, assembles a token-budgeted context with `E1…En` aliases, and generates structured claims that cite those aliases. Validation maps the aliases back to stable evidence IDs and logs any that don't resolve. The three conditions differ only in the repository branch:

| Condition | Repository retrieval |
|---|---|
| **A. Langflow-style baseline** | Top-k AST code chunks from a Chroma index of the pinned repository. |
| **B. OpenWiki** | `openwiki_search` and `openwiki_read` over MCP, then resolving the selected sections' Claim evidence (`repo://path#Lx-Ly`) and symbol references to original spans at the same commit. |
| **C. Both** | A and B in parallel; the shared reranker picks from both candidate pools under the same pool and context budget (added after the dev pilot). |

All conditions share the PDF retrieval, the item-declared Tavily Web policy (record/replay store), the LLM listwise reranker, the context budget, the generator, and the citation format. `dwb experiment check` enforces this for every manifest pair (A/B, A/C, B/C).

## Benchmark

- **Repositories:** Flask 3.1.2 and Requests v2.32.5, pinned in [`configs/repos.yaml`](configs/repos.yaml). Flask's PDF sources are three Flask books; Requests uses web pages (RFCs, MDN) as external sources.
- **Frozen test sets (2026-11-22):** Flask 30 questions (10 [SWE-QA](https://huggingface.co/datasets/swe-qa/SWE-QA-Benchmark) public items, 17 authored, 3 unanswerable controls) and Requests 20 (10 public, 8 authored, 2 controls). Authored items carry required claims and annotated evidence spans; some need code plus a book or a web specification. A separate development set (10 + 7) was used for the pilot. Details: [`docs/benchmark-and-evaluation.md`](docs/benchmark-and-evaluation.md) and [`data/questions/README.md`](data/questions/README.md).
- **Scoring:** offline, over saved traces: span recall, required-claim correctness, citation support and coverage, per-stage cost, all reported as paired differences between conditions (B − A primary; C − A and C − B secondary). DeepEval runs as optional diagnostics.

## Results

On the frozen test sets, replacing vector search with the wiki route (B − A) lowered required-claim correctness by 0.20 in both repositories, mainly because the wiki route never reached the needed code for 20–39% of the questions. Combining both routes (C) recovered those losses but added little over vector search alone (+0.02 Flask, +0.06 Requests). The wiki route was 12–14% cheaper in tokens and about 10% faster per question, but the most expensive per correct answer; the combined route cost 10–25% more tokens than vector search, with no extra latency. Citation support stayed between 0.79 and 0.90 in every condition.

<p align="center">
  <img src="docs/results/figures/fig_paired_outcomes.png" alt="Questions on which the second condition of each pair did better, tied or worse, per repository" width="640">
</p>

- Full results, interpretation, limitations and practitioner guidance: [`docs/results/2026-11-23-test-set-results.md`](docs/results/2026-11-23-test-set-results.md)
- Statistical tests (bootstrap intervals, sign, Wilcoxon and permutation tests, rank-biserial effect sizes) and how to read them: [`docs/results/2026-11-23-statistical-tests.md`](docs/results/2026-11-23-statistical-tests.md)
- Per-question scores, judge verdicts and costs: [`reports/`](reports/)

## Reproducing

[`docs/reproducing.md`](docs/reproducing.md) lists what is published and gives three levels:

1. **Recompute every statistic and figure** from the published per-question scores, with no API keys:
   ```bash
   pip install -e '.[analysis]'
   python scripts/paired_stats.py --reports reports --out docs/results/stats
   python scripts/result_figures.py
   ```
2. **Rerun the experiment** with the published manifests, wiki snapshots and recorded Web captures (needs an OpenAI key, the pinned checkouts, and your own copies of the three Flask books, which are not redistributed).
3. **Regenerate the wikis** with OpenWiki 0.9.0 (results will differ; generation is not deterministic).

## Setup

```bash
git clone https://github.com/andresdp/design-wiki-bridge.git
cd design-wiki-bridge
python3.11 -m venv .venv && source .venv/bin/activate   # Python 3.11 or later
pip install -e '.[analysis]'                            # the `dwb` command plus the analysis scripts
npm install -g openwiki@0.9.0                           # only for wiki sources (conditions B and C)
```

For the research harness, put `OPENAI_API_KEY` (and `TAVILY_API_KEY` for live web search) in a `.env` file in this folder and run `dwb` from here. As a tool in another repository, `dwb init` stores the keys in that repository's `.dwb/.env`.

## Usage

`dwb` works in two modes with the same commands. The full guide is **[docs/usage.md](docs/usage.md)**. The architecture and design decisions are in **[docs/architecture.md](docs/architecture.md)**.

**As a tool, inside any git repository:**

```bash
cd ~/code/some-repo
dwb init                      # guided setup → writes .dwb/config.yaml (models, PDFs, web, wiki, keys)
dwb index                     # indexes everything the config lists, for the HEAD commit
dwb chat                      # interactive; /wiki /pdf /web on|off
dwb ask "How are redirects followed?" --pdf --web
dwb status                    # what is indexed, and whether HEAD moved since
```

**As the research harness, from this folder:**

```bash
dwb ask "How does Flask answer OPTIONS?" --repo flask --wiki
dwb index code flask   ·   dwb index pdf configs/pdfs/flask.yaml   ·   dwb wiki snapshot flask …
dwb experiment check configs/manifests/flask-A.yaml configs/manifests/flask-B.yaml
dwb experiment run configs/manifests/flask-A.yaml --web-only           # record the web results once
for c in A B C; do dwb experiment run configs/manifests/flask-$c.yaml --web-mode replay; done
dwb experiment run configs/manifests/flask-C.yaml --web-mode replay --resume   # after a stop
dwb experiment evaluate runs/flask-A-test-001 runs/flask-B-test-001 --out reports/flask-test-AB --deepeval
```

The repository is always a source; the wiki, PDFs, and the web are optional. Answers cite original code, PDF pages, and web pages, never wiki text. In `ask` and `chat`, `--wiki` currently replaces vector search (condition B), which was the weaker configuration in the test runs; vector search is the default.

## Development

```bash
pytest                              # offline suite (tests marked `live` are skipped)
pytest -m live                      # needs API keys and the local wiki snapshots
ruff check src tests
```

## Layout

```
configs/       repos.yaml (pinned SHAs), manifests/ (one per repo and condition), pdfs/, wikis/, chat.yaml, eval.yaml
src/dwb/       evidence, manifest, trace, budget, rerank, generate, graph, runner, chat, workspace, cli
  benchmark/   question schema, SWE-QA loader, freeze
  retrieval/   chunking, Chroma code/PDF indexes, OpenWiki client
  web/         Tavily record/replay store
  eval/        matching, recall, claim judges, DeepEval diagnostics, report
  prompt_files/  versioned generator, sufficiency and judge prompts (hashed into manifests)
data/questions/  test/ (frozen), dev/, selections/, drafts/ (provenance)
docs/          reproducing.md, usage.md (guide), architecture.md, benchmark-and-evaluation.md (protocol),
               study-design.md, results/ (findings, statistics, figures), plans/, spikes/
scripts/       paired_stats.py (statistical tests), result_figures.py (figures)
reports/       evaluation reports of the test runs (per-question scores, judge verdicts, cost)
runs/          manifest and summary of each test run (full traces are not published)
artifacts/     wikis/ and tavily/ are published (wiki snapshots, recorded Web captures);
               checkouts, indexes, SWE-QA files and books are local only
```

## License

The code and documentation are released under the [MIT License](LICENSE). The benchmark questions derived from [SWE-QA](https://huggingface.co/datasets/swe-qa/SWE-QA-Benchmark) keep that dataset's terms. Flask and Requests are © their authors (BSD-3-Clause and Apache-2.0). The recorded Web captures are excerpts of third-party pages, included only to replay the runs.
