"""Result figures from the saved paired reports (deterministic, no API calls).

Reads reports/<repo>-test-{AB,AC,BC}/paired_summary.csv and
docs/results/stats/paired_stats.csv; writes each figure as PDF and PNG:

  fig_cost_vs_correctness  tokens per question vs claim correctness
  fig_paired_outcomes      questions better / tied / worse per comparison, with sign tests
  fig_stage_funnel         candidate recall -> final-context recall -> claim correctness

All values are over the primary questions (Flask n=25, Requests n=18). Needs
matplotlib (pip install -e '.[analysis]').

    python scripts/result_figures.py              # writes docs/results/figures/
"""

from __future__ import annotations

import argparse
import csv
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

REPOS = ("flask", "requests")
REPO_LABEL = {"flask": "Flask", "requests": "Requests"}
CONDS = ("A", "B", "C")
# Categorical slots 1-3 of the reference palette (validated all-pairs, light mode).
COLOR = {"A": "#257de0", "B": "#f47230", "C": "#00b894"}
MARKER = {"A": "o", "B": "s", "C": "^"}
COND_LABEL = {"A": "A: vector search", "B": "B: wiki-guided", "C": "C: both"}
TEXT = "#191919"
TEXT2 = "#666666"
GRID = "#e3e3e3"
BETTER, TIED, WORSE = "#257de0", "#c8c8c8", "#f47230"

USED_METRICS = {"recall_candidates", "recall_final", "correctness", "total_tokens"}
TEXTWIDTH_IN = 4.8  # one-column journal text block, ~12.2 cm


def style() -> None:
    plt.rcParams.update(
        {
            "font.family": "serif",
            "font.serif": ["Times New Roman", "Times", "STIXGeneral", "DejaVu Serif"],
            "mathtext.fontset": "stix",
            "font.size": 8,
            "axes.titlesize": 8.5,
            "axes.labelsize": 8,
            "xtick.labelsize": 7.5,
            "ytick.labelsize": 7.5,
            "legend.fontsize": 7.5,
            "axes.edgecolor": TEXT2,
            "axes.labelcolor": TEXT,
            "xtick.color": TEXT2,
            "ytick.color": TEXT2,
            "axes.linewidth": 0.6,
            "xtick.major.width": 0.6,
            "ytick.major.width": 0.6,
            "pdf.fonttype": 42,
            "savefig.bbox": "tight",
            "savefig.pad_inches": 0.02,
        }
    )


def load_means(reports: Path) -> dict[str, dict[str, dict[str, float]]]:
    """means[repo][metric][cond] over the primary questions."""
    means: dict[str, dict[str, dict[str, float]]] = {}
    for repo in REPOS:
        m: dict[str, dict[str, float]] = {}
        for pair in ("AB", "AC", "BC"):
            path = reports / f"{repo}-test-{pair}" / "paired_summary.csv"
            with path.open() as fh:
                for row in csv.DictReader(fh):
                    x, y = pair
                    kx, ky = f"mean_{x}", f"mean_{y}"
                    if row["subset"] != "primary" or row["metric"] not in USED_METRICS:
                        continue
                    d = m.setdefault(row["metric"], {})
                    for cond, key in ((x, kx), (y, ky)):
                        val = float(row[key])
                        if cond in d and abs(d[cond] - val) > 1e-6:
                            raise ValueError(f"{repo} {row['metric']} {cond}: {d[cond]} != {val}")
                        d[cond] = val
        means[repo] = m
    return means


def load_stats(stats_csv: Path) -> dict[tuple[str, str], dict[str, float]]:
    out = {}
    with stats_csv.open() as fh:
        for row in csv.DictReader(fh):
            if row["metric"] == "correctness" and row["repo"] in REPOS:
                out[(row["repo"], row["pair"])] = {
                    "diff": float(row["mean_diff"]),
                    "better": int(row["n_higher"]),
                    "tied": int(row["n_equal"]),
                    "worse": int(row["n_lower"]),
                    "p": float(row["p_sign"]),
                }
    return out


def fmt_p(p: float) -> str:
    return f"p = {p:.3f}".replace("0.", ".") if p >= 0.001 else "p < .001"


def fig_cost(means, out: Path) -> None:
    fig, ax = plt.subplots(figsize=(TEXTWIDTH_IN, 2.9))
    for repo in REPOS:
        tok = means[repo]["total_tokens"]
        cor = means[repo]["correctness"]
        xs = [tok[c] / 1000 for c in CONDS]
        ys = [cor[c] for c in CONDS]
        for c, x, y in zip(CONDS, xs, ys, strict=True):
            ax.scatter(x, y, s=46, marker=MARKER[c], color=COLOR[c], edgecolor="white",
                       linewidth=1.2, zorder=3)
            left = repo == "requests" and c == "C"
            ax.annotate(REPO_LABEL[repo], (x, y), xytext=(-7 if left else 7, 0),
                        textcoords="offset points", ha="right" if left else "left",
                        va="center", fontsize=7, color=TEXT2, fontstyle="italic",
                        bbox=dict(boxstyle="square,pad=0.1", fc="white", ec="none"), zorder=4)
    # Iso-efficiency lines: correctness = tokens / T (T = tokens per unit correctness).
    x0, x1 = 19.0, 29.5
    y0, y1 = 0.30, 0.80
    for t in (30, 40, 50, 60):
        ax.plot([x0, x1], [x0 / t, x1 / t], color=TEXT2, lw=0.6, ls=(0, (3, 3)), zorder=1)
        if x1 / t <= y1:
            ax.text(x1 + 0.15, x1 / t, f"{t}k", ha="left", va="center", fontsize=6.5, color=TEXT2)
        else:
            ax.text(y1 * t, y1 + 0.006, f"{t}k", ha="center", va="bottom", fontsize=6.5,
                    color=TEXT2)
    ax.set_xlim(x0, x1)
    ax.set_ylim(y0, y1)
    ax.set_xlabel("LLM tokens per question (thousands)")
    ax.set_ylabel("Claim correctness")
    ax.grid(color=GRID, lw=0.5, zorder=0)
    ax.spines[["top", "right"]].set_visible(False)
    handles = [plt.Line2D([], [], ls="", marker=MARKER[c], color=COLOR[c], markersize=6,
                          label=COND_LABEL[c]) for c in CONDS]
    handles.append(plt.Line2D([], [], color=TEXT2, lw=0.6, ls=(0, (3, 3)),
                              label="tokens per unit correctness"))
    leg = ax.legend(handles=handles, loc="lower right", frameon=True, handletextpad=0.4,
                    framealpha=1, borderpad=0.4)
    leg.get_frame().set_edgecolor("none")
    save(fig, out, "fig_cost_vs_correctness")
    plt.close(fig)


def fig_paired(stats, out: Path) -> None:
    pairs = (("AB", "B − A"), ("AC", "C − A"), ("BC", "C − B"))
    rows = [(repo, p, lab) for repo in REPOS for p, lab in pairs]
    fig, ax = plt.subplots(figsize=(TEXTWIDTH_IN, 2.6))
    h = 0.62
    ypos = []
    y = 0.0
    for i, (repo, _, _) in enumerate(rows):
        if i and rows[i - 1][0] != repo:
            y += 0.55  # gap between repositories
        ypos.append(y)
        y += 1
    gap = 0.12  # surface gap between segments, in question units
    for (repo, pair, lab), yy in zip(rows, ypos, strict=True):
        s = stats[(repo, pair)]
        w, t, b = s["worse"], s["tied"], s["better"]
        left = -(w + t / 2)
        for n, color, txtc in ((w, WORSE, "white"), (t, TIED, TEXT), (b, BETTER, "white")):
            if n:
                ax.barh(yy, n - gap, left=left + gap / 2, height=h, color=color, zorder=2)
                ax.text(left + n / 2, yy, str(n), ha="center", va="center", fontsize=7,
                        color=txtc, zorder=3)
            left += n
        ax.text(-24.4, yy, lab, ha="left", va="center", fontsize=8, color=TEXT)
        diff = f"{s['diff']:+.2f}".replace("-", "−")
        ax.text(31.4, yy, f"Δ = {diff}, {fmt_p(s['p'])}", ha="right", va="center",
                fontsize=7, color=TEXT2)
    for repo in REPOS:
        ys = [yy for (r, _, _), yy in zip(rows, ypos, strict=True) if r == repo]
        n = sum(stats[(repo, "AB")][k] for k in ("worse", "tied", "better"))
        ax.text(-24.4, min(ys) - 0.62, f"{REPO_LABEL[repo]} (n = {n})", ha="left", va="center",
                fontsize=8, fontweight="bold", color=TEXT)
    ax.axvline(0, color=TEXT2, lw=0.6, zorder=1)
    ax.set_xlim(-24.5, 31.5)
    ax.set_ylim(max(ypos) + 0.6, min(ypos) - 1.05)
    ax.set_yticks([])
    ax.set_xticks([-15, -10, -5, 0, 5, 10, 15])
    ax.set_xticklabels(["15", "10", "5", "0", "5", "10", "15"])
    ax.set_xlabel("Questions where the second condition did worse / tied / better", x=0.43)
    ax.spines[["top", "right", "left"]].set_visible(False)
    handles = [plt.Rectangle((0, 0), 1, 1, color=c) for c in (WORSE, TIED, BETTER)]
    ax.legend(handles, ["worse", "tied", "better"], loc="upper center", ncol=3, frameon=False,
              bbox_to_anchor=(0.43, 1.12), handlelength=1.2, columnspacing=1.2)
    save(fig, out, "fig_paired_outcomes")
    plt.close(fig)


def fig_funnel(means, out: Path) -> None:
    stages = (("recall_candidates", "Candidate\nrecall"),
              ("recall_final", "Final-context\nrecall"),
              ("correctness", "Claim\ncorrectness"))
    fig, axes = plt.subplots(1, 2, figsize=(TEXTWIDTH_IN, 2.5), sharey=True)
    x = range(len(stages))
    for ax, repo in zip(axes, REPOS, strict=True):
        for c in CONDS:
            ys = [means[repo][m][c] for m, _ in stages]
            ax.plot(x[:2], ys[:2], color=COLOR[c], lw=2, zorder=2)
            ax.plot(x[1:], ys[1:], color=COLOR[c], lw=1.2, ls=(0, (2, 2)), zorder=2)
            ax.scatter(x, ys, s=34, marker=MARKER[c], color=COLOR[c], edgecolor="white",
                       linewidth=1.2, zorder=3)
        ends = sorted((means[repo]["correctness"][c], c) for c in CONDS)
        placed: list[float] = []
        for yv, c in ends:  # nudge end labels apart (min 0.035)
            yl = max(yv, placed[-1] + 0.035) if placed else yv
            placed.append(yl)
            ax.text(2.12, yl, c, va="center", fontsize=7.5, color=TEXT)
        ax.axvspan(1.5, 2.45, color="#f4f4f4", zorder=0)
        n = {"flask": 25, "requests": 18}[repo]
        ax.set_title(f"{REPO_LABEL[repo]} (n = {n})", color=TEXT)
        ax.set_xticks(list(x))
        ax.set_xticklabels([lab for _, lab in stages])
        ax.set_xlim(-0.25, 2.45)
        ax.grid(axis="y", color=GRID, lw=0.5, zorder=0)
        ax.spines[["top", "right"]].set_visible(False)
    axes[0].set_ylim(0.3, 0.85)
    axes[0].set_ylabel("Mean score (primary questions)")
    handles = [plt.Line2D([], [], color=COLOR[c], marker=MARKER[c], lw=2, markersize=5,
                          label=COND_LABEL[c]) for c in CONDS]
    fig.legend(handles=handles, loc="upper center", ncol=3, frameon=False,
               bbox_to_anchor=(0.5, 1.06))
    fig.tight_layout(w_pad=1.2)
    save(fig, out, "fig_stage_funnel")
    plt.close(fig)


def save(fig, out: Path, name: str) -> None:
    fig.savefig(out / f"{name}.pdf", metadata={"CreationDate": None})  # byte-stable
    fig.savefig(out / f"{name}.png", dpi=200)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--reports", type=Path, default=Path("reports"))
    ap.add_argument("--stats", type=Path, default=Path("docs/results/stats/paired_stats.csv"))
    ap.add_argument("--out", type=Path, default=Path("docs/results/figures"))
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    style()
    means = load_means(args.reports)
    stats = load_stats(args.stats)
    fig_cost(means, args.out)
    fig_paired(stats, args.out)
    fig_funnel(means, args.out)
    for repo in REPOS:
        tok, cor = means[repo]["total_tokens"], means[repo]["correctness"]
        row = {c: f"{tok[c] / 1000:.1f}k / {cor[c]:.3f} = {tok[c] / cor[c] / 1000:.1f}k"
               for c in CONDS}
        print(repo, row)


if __name__ == "__main__":
    main()
