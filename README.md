<p align="center">
  <img src="docs/assets/icon.svg" alt="design-wiki-bridge icon: a PDF, a code file and the Web converge into one cited answer" width="128">
</p>

# Design Wiki Bridge

A hybrid retrieval-augmented generation (RAG) approach for answering questions about software repositories, with answers you can verify against the original sources.

When developers investigate a code repository, the information they need is spread across the source code, technical documentation (books, specifications) and the Web. Large language models offer conversational access to that knowledge, but they can produce plausible yet unsupported statements, and without traceability users cannot check them. This project combines the three kinds of sources in one pipeline and makes every answer **traceable**: an answer is a set of independently verifiable claims, and each claim cites an evidence item with an exact locator (a code span at a pinned commit, file path and line range; a PDF page; or a captured Web passage).

The approach also uses an **LLM-generated repository wiki** ([LangChain OpenWiki](https://github.com/langchain-ai/openwiki)) as an additional way to navigate the code. Such wikis describe the architecture and link conceptual descriptions to the implementation. Instead of only matching the question against code chunks by embedding similarity, the system can search the wiki, read the relevant sections and follow their references to the original code. The wiki is used only for navigation: claims always cite the original code, never wiki text.

The pipeline is packaged as **`dwb`**, a command-line tool that developers can use to ask cited questions about their own repositories, and that also runs the reproducible experiments reported here. This repository holds the tool, the benchmark, and the study's data and results. It extends an earlier conference version of the system, a Langflow prototype, whose weakest points were source attribution and embedding-only code retrieval.

## Approach

<p align="center">
  <img src="docs/assets/approach-phases.png" alt="The three phases of the hybrid RAG pipeline: ingestion and normalization, query processing and retrieval, and augmented response generation" width="900">
</p>

The pipeline is a LangGraph workflow with three phases:

1. **Ingestion and normalization.** PDFs are indexed per page. Code is split along its syntax tree (functions, methods, class headers) with file path and line range, and embedded into a Chroma index. The OpenWiki snapshot is kept for search and reading. Every item keeps its provenance.
2. **Query processing and retrieval.** The question is normalized and routed to the sources it allows. Repository evidence comes from one of three retrieval modes (below), alongside optional PDF retrieval. Web search (Tavily) runs only when a judge finds the local evidence insufficient. Candidates are merged, reranked by an LLM listwise reranker, and assembled into a token-budgeted context of evidence items `E1…En`.
3. **Augmented response generation.** The model writes the answer as claims that cite evidence items, or as gap claims ("not established by the evidence") when the evidence is missing. Citation validation maps each cited alias back to its evidence item and logs any that do not resolve.

The three retrieval modes differ only in how repository evidence is found; everything else is shared:

| Mode | Repository retrieval |
|---|---|
| **A. Vector-based code search** | Top-k AST code chunks from a Chroma index of the pinned repository. |
| **B. Wiki-guided retrieval** | OpenWiki search and section reads (over MCP), then resolving the sections' code references (`repo://path#Lx-Ly`) and symbols to original spans at the same commit. |
| **C. Combined** | A and B in parallel; the shared reranker picks from both candidate pools under the same context budget. |

Implementation details and design decisions: [`docs/architecture.md`](docs/architecture.md). The study design: [`docs/study-design.md`](docs/study-design.md).

## Research questions

1. **Evidence retrieval:** how does wiki-guided retrieval, alone or combined with vector code search, affect the retrieval of relevant evidence for repository and cross-source questions?
2. **Answer quality:** how do the retrieval modes compare in claim correctness and citation support?
3. **Efficiency:** what are their trade-offs in token consumption, response latency and wiki generation cost?

## Benchmark

- **Repositories:** Flask 3.1.2 and Requests v2.32.5, pinned in [`configs/repos.yaml`](configs/repos.yaml). Flask's PDF sources are three Flask books; Requests uses web pages (RFCs, MDN) as external sources.
- **Frozen test sets (2026-11-22):** Flask 30 questions (10 [SWE-QA](https://huggingface.co/datasets/swe-qa/SWE-QA-Benchmark) public items, 17 authored, 3 unanswerable controls) and Requests 20 (10 public, 8 authored, 2 controls). Authored items carry required claims and annotated evidence spans; some need code plus a book or a web specification. A separate development set (10 + 7) was used for the pilot. Details: [`docs/benchmark-and-evaluation.md`](docs/benchmark-and-evaluation.md) and [`data/questions/README.md`](data/questions/README.md).
- **Scoring:** offline, over saved traces: span recall, required-claim correctness, citation support and coverage, per-stage cost, all reported as paired differences between conditions (B − A primary; C − A and C − B secondary). DeepEval runs as optional diagnostics.

## Results

On the frozen test sets, replacing vector search with the wiki route (B − A) lowered required-claim correctness by 0.20 in both repositories, mainly because the wiki route never reached the needed code for 20–39% of the questions. Combining both routes (C) recovered those losses but added little over vector search alone (+0.02 Flask, +0.06 Requests). The wiki route was 12–14% cheaper in tokens and about 10% faster per question, but the most expensive per correct answer; the combined route cost 10–25% more tokens than vector search, with no extra latency. Citation support stayed between 0.79 and 0.90 in every condition.

**Paired outcomes.** For each pair of conditions, the number of primary questions on which the second condition did worse, tied or better (Δ: mean difference in claim correctness; p: exact sign test):

<p align="center">
  <img src="docs/results/figures/fig_paired_outcomes.png" alt="Questions on which the second condition of each pair did better, tied or worse, per repository" width="640">
</p>

**Where evidence is lost.** Evidence recall among the retrieved candidates, recall in the final context after reranking, and the resulting claim correctness:

<p align="center">
  <img src="docs/results/figures/fig_stage_funnel.png" alt="Candidate recall, final-context recall and claim correctness per condition and repository" width="640">
</p>

**Cost against quality.** Tokens per question against claim correctness; dashed lines mark equal tokens per unit of correctness:

<p align="center">
  <img src="docs/results/figures/fig_cost_vs_correctness.png" alt="Tokens per question against claim correctness for each condition and repository" width="640">
</p>

All three figures cover the primary questions (Flask n = 25, Requests n = 18) and are generated by `python scripts/result_figures.py`.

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
