"""Headline graphic for the top of the README (4:5 portrait, sized for LinkedIn).

Reads the files scripts/analyze.py writes to outputs/metrics/, so it runs
without re-pulling the SEC insider filings.

Usage: python scripts/headline_card.py
"""
import json

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

import config

OUT = config.FIGURES / "headline_card.png"
METRICS = config.FIGURES.parent / "metrics"

# Light, muted palette shared by all my portfolio headline graphics.
BG, INK, INK2, GRID = "#fafaf7", "#1a1a1a", "#5f5f5a", "#e3e2dc"
WARM, CONTEXT, TRACK = "#c0623a", "#a3a29c", "#e8e7e1"
plt.rcParams["font.family"] = ["Inter", "DejaVu Sans"]


def main():
    summary = json.loads((METRICS / "network_summary.json").read_text())
    rvr = summary["real_vs_random"]
    base = pd.read_csv(METRICS / "baseline_runs.csv")
    comp = pd.read_csv(METRICS / "company_metrics.csv")
    real = rvr["same_sector_link_share"]["real"]
    shuffled = base["same_sector_link_share"]

    fig = plt.figure(figsize=(7.2, 9), dpi=200, facecolor=BG)
    fig.text(0.06, 0.955, "S&P 500 boards share directors with", fontsize=19, color=INK, fontweight="bold")
    fig.text(0.06, 0.925, "their own industry far more than chance", fontsize=19, color=INK, fontweight="bold")
    fig.text(0.06, 0.895, f"{rvr['companies']['real']} large U.S. companies linked by "
             f"{summary['people_on_2plus_boards']} people who sit on two or more of their boards",
             fontsize=10.5, color=INK2)

    fig.text(0.06, 0.815, f"{100 * real:.1f}%", fontsize=40, color=INK, fontweight="bold")
    fig.text(0.06, 0.795, f"of board links join two companies in\nthe same sector ({100 * shuffled.mean():.1f}% by chance)",
             fontsize=10, color=INK, va="top")
    iso = rvr["isolated_share"]
    fig.text(0.54, 0.815, f"{round(iso['real'] * rvr['companies']['real'])}", fontsize=40, color=INK, fontweight="bold")
    fig.text(0.54, 0.795, f"companies share no director with any\nother ({iso['ratio_real_to_random']:.1f}× the random rate)",
             fontsize=10, color=INK, va="top")

    # Main chart: the real same-sector share against 1,000 random reshuffles of the same seats.
    fig.text(0.06, 0.715, "Same-industry links are almost three times what chance gives", fontsize=13, color=INK,
             fontweight="bold")
    fig.text(0.06, 0.695, f"Share of links within one sector: {len(base):,} random reshuffles of the same board seats "
             "(gray) vs the real network", fontsize=8.5, color=INK2)
    ax = fig.add_axes([0.08, 0.43, 0.86, 0.23], facecolor=BG)
    ax.hist(shuffled * 100, bins=30, color=CONTEXT, edgecolor=BG, linewidth=0.6, zorder=2)
    ax.axvline(real * 100, color=WARM, lw=2.5, zorder=3)
    ymax = ax.get_ylim()[1]
    ax.text(real * 100 - 0.4, ymax * 0.92, f"Real network\n{100 * real:.1f}%", ha="right", va="top",
            fontsize=9, color=INK, fontweight="bold")
    ax.text(shuffled.mean() * 100, ymax * 1.02, "Random reshuffles", ha="center", fontsize=8.5, color=INK2)
    ax.set_xlim(5, 36)
    ax.set_xticks([5, 10, 15, 20, 25, 30, 35], ["5", "10", "15", "20", "25", "30", "35%"])
    ax.set_yticks([])
    ax.tick_params(length=0, labelsize=8.5, colors=INK2)
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.spines["bottom"].set_color(INK)

    # Bottom: companies that hold the web together.
    fig.text(0.06, 0.345, "A few consumer and industrial names hold it together", fontsize=13, color=INK,
             fontweight="bold")
    fig.text(0.06, 0.325, "Companies on the most shortest paths between other boards (betweenness)",
             fontsize=8.5, color=INK2)
    top = comp.nlargest(5, "betweenness")
    bx = fig.add_axes([0.06, 0.08, 0.88, 0.22], facecolor=BG)
    scale = top["betweenness"].max() * 1.15
    for i, r in enumerate(top.itertuples()):
        bx.barh(i, scale, color=TRACK, height=0.38, zorder=1)
        bx.barh(i, r.betweenness, color=WARM if i == 0 else CONTEXT, height=0.38, zorder=2)
        bx.text(0, i - 0.42, f"{r.company}  ·  {r.sector}", fontsize=8.5, color=INK, va="center")
        bx.text(scale, i - 0.42, f"links to {r.degree} boards", fontsize=8.5, color=INK2, va="center", ha="right")
    bx.set_xlim(0, scale)
    bx.set_ylim(len(top) - 0.5, -0.8)
    bx.axis("off")

    q0, q1 = (f"Q{q[-1]} {q[:4]}" for q in (summary["window_quarters"][0], summary["window_quarters"][-1]))
    fig.text(0.06, 0.03, f"Directors with insider filings from {q0} to {q1}. Shuffles keep each company's board size and each person's seat count.\n"
             "Source: SEC insider filings (Forms 3, 4, 5). Network analysis and chart: Percy Thomas.",
             fontsize=7, color=INK2)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT, facecolor=BG)
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
