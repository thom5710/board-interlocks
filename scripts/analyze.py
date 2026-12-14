"""Network metrics, a random baseline, README charts and Gephi files.

Inputs: data/interim/*.parquet from build_network.py
Outputs:
    outputs/metrics/network_summary.json   headline numbers, real vs random
    outputs/metrics/company_metrics.csv    one row per company
    outputs/metrics/director_metrics.csv   one row per person on 2+ boards
    outputs/metrics/baseline_runs.csv      every random run (for transparency)
    outputs/gephi/company_network.gexf     open in Gephi
    outputs/gephi/director_network.gexf    people on 2+ boards and their links
    outputs/figures/*.png                  charts for the README

Key choices (each is explained in docs/design_decisions.md)
- Betweenness is computed unweighted: here a heavier edge means a stronger tie,
  not a longer distance, so feeding weights in as distances would be backwards.
- Communities come from Louvain (fixed seed) so they're reproducible; Gephi's
  modularity tool uses the same method, so the two should broadly agree.
- The random baseline keeps every person's number of boards and every
  company's number of directors, and shuffles who sits where. Comparing the
  real network to these shuffles shows which patterns go beyond what board
  sizes alone would produce.
"""
from __future__ import annotations

import argparse
import json

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import networkx as nx
import numpy as np
import pandas as pd
from scipy import sparse

import config

METRICS = config.ROOT / "outputs" / "metrics"
SEED = 42

# Chart styling: one accent hue, gray for the baseline, recessive axes.
ACCENT = "#257de0"      # real data
CONTRAST = "#f47230"    # the single "real value" marker on baseline charts
BASELINE = "#b8b8b8"
TEXT = "#191919"
MUTED = "#666666"
SECTOR_COLORS = ["#257de0", "#f47230", "#00b894", "#f2a600",
                 "#ee7fac", "#008a17", "#6a4ce2"]  # top 7 sectors; rest = Other
OTHER = "#b8b8b8"


def style_axes(ax):
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color("#d0d0d0")
    ax.tick_params(colors=MUTED, labelsize=9)
    ax.grid(axis="x", color="#ececec", linewidth=0.8)
    ax.set_axisbelow(True)


# ---------------------------------------------------------------------------
# Load
# ---------------------------------------------------------------------------
def load():
    seats = pd.read_parquet(config.INTERIM / "board_seat.parquet")
    companies = pd.read_parquet(config.INTERIM / "dim_company.parquet")
    directors = pd.read_parquet(config.INTERIM / "dim_director.parquet")
    edges_c = pd.read_parquet(config.INTERIM / "edge_company.parquet")
    edges_d = pd.read_parquet(config.INTERIM / "edge_director.parquet")
    return seats, companies, directors, edges_c, edges_d


def company_graph(companies, edges_c) -> nx.Graph:
    g = nx.Graph()
    present = companies[companies["n_directors_found"] > 0]
    for r in present.itertuples():
        g.add_node(int(r.issuer_cik), label=r.ticker, company=r.company,
                   sector=r.gics_sector, n_directors=int(r.n_directors_found))
    for r in edges_c.itertuples():
        g.add_edge(int(r.source), int(r.target), weight=int(r.weight))
    return g


# ---------------------------------------------------------------------------
# Whole-network statistics (used for both the real network and the shuffles)
# ---------------------------------------------------------------------------
def network_stats(g: nx.Graph, sector: dict[int, str]) -> dict:
    n = g.number_of_nodes()
    lcc = max(nx.connected_components(g), key=len) if n else set()
    same = sum(1 for u, v in g.edges() if sector.get(u) == sector.get(v))
    return {
        "companies": n,
        "links": g.number_of_edges(),
        "isolated_share": sum(1 for _, d in g.degree() if d == 0) / n if n else 0,
        "largest_component_share": len(lcc) / n if n else 0,
        "avg_clustering": nx.average_clustering(g) if n else 0,
        "same_sector_link_share": same / g.number_of_edges() if g.number_of_edges() else 0,
        "mean_degree": 2 * g.number_of_edges() / n if n else 0,
    }


def project_from_matrix(b: sparse.csr_matrix, company_ids: np.ndarray) -> nx.Graph:
    """Company x company = B^T B; off-diagonal nonzeros are shared directors."""
    c = (b.T @ b).tocoo()
    g = nx.Graph()
    g.add_nodes_from(company_ids.tolist())
    mask = c.row < c.col
    g.add_weighted_edges_from(
        zip(company_ids[c.row[mask]].tolist(), company_ids[c.col[mask]].tolist(),
            c.data[mask].tolist())
    )
    return g


def random_baseline(seats: pd.DataFrame, sector: dict[int, str], runs: int) -> pd.DataFrame:
    """Bipartite configuration model.

    Each seat is a (person, company) pair. Shuffling the company side of the
    list keeps every person's board count and every company's board size
    exactly, and randomizes who sits with whom. The rare shuffle that puts a
    person on the same board twice is collapsed to one seat (well under 1%).
    """
    rng = np.random.default_rng(SEED)
    people, p_idx = np.unique(seats["owner_cik"].to_numpy(), return_inverse=True)
    comps, c_idx = np.unique(seats["issuer_cik"].to_numpy(), return_inverse=True)
    rows = []
    for i in range(runs):
        shuffled = rng.permutation(c_idx)
        b = sparse.csr_matrix(
            (np.ones(len(p_idx)), (p_idx, shuffled)), shape=(len(people), len(comps))
        )
        b.data[:] = 1  # collapse duplicate seats
        rows.append(network_stats(project_from_matrix(b, comps), sector))
        if (i + 1) % 100 == 0:
            print(f"  baseline run {i + 1}/{runs}")
    return pd.DataFrame(rows)


def compare(real: dict, base: pd.DataFrame) -> dict:
    out = {}
    for k, v in real.items():
        mean, sd = base[k].mean(), base[k].std(ddof=1)
        out[k] = {
            "real": round(v, 4),
            "random_mean": round(mean, 4),
            "random_sd": round(sd, 4),
            "ratio_real_to_random": round(v / mean, 3) if mean else None,
            "z_score": round((v - mean) / sd, 2) if sd else None,
            # share of random runs at least as extreme on the same side as the real value
            "empirical_p": round(
                float(((base[k] >= v) if v >= mean else (base[k] <= v)).mean()), 4
            ),
        }
    return out


# ---------------------------------------------------------------------------
# Node-level metrics
# ---------------------------------------------------------------------------
def company_metrics(g: nx.Graph) -> tuple[pd.DataFrame, list]:
    btw = nx.betweenness_centrality(g, normalized=True)
    lcc = g.subgraph(max(nx.connected_components(g), key=len))
    eig = nx.eigenvector_centrality_numpy(lcc, weight="weight") if len(lcc) > 2 else {}
    comms = nx.community.louvain_communities(g, weight="weight", seed=SEED)
    comm_of = {n: i for i, c in enumerate(sorted(comms, key=len, reverse=True)) for n in c}
    nx.set_node_attributes(g, comm_of, "community")
    nx.set_node_attributes(g, btw, "betweenness")
    nx.set_node_attributes(g, {n: eig.get(n, 0.0) for n in g}, "eigenvector")
    nx.set_node_attributes(g, dict(g.degree()), "degree")
    nx.set_node_attributes(g, dict(g.degree(weight="weight")), "weighted_degree")
    df = pd.DataFrame.from_dict(dict(g.nodes(data=True)), orient="index")
    df.index.name = "issuer_cik"
    return df.reset_index().sort_values("betweenness", ascending=False), comms


def director_graph(directors, edges_d, seats, companies) -> tuple[nx.Graph, pd.DataFrame]:
    """People on 2+ boards are the ones who create interlocks, so that's who we map."""
    multi = directors[directors["n_boards"] >= 2]
    keep = set(multi["owner_cik"].astype(int))
    g = nx.Graph()
    tick = companies.set_index("issuer_cik")["ticker"].to_dict()
    boards = seats.groupby("owner_cik")["issuer_cik"].apply(
        lambda s: ";".join(sorted(str(tick.get(c, c)) for c in s))
    )
    for r in multi.itertuples():
        g.add_node(int(r.owner_cik), label=r.director_name, n_boards=int(r.n_boards),
                   boards=boards.get(r.owner_cik, ""))
    e = edges_d[edges_d["source"].isin(keep) & edges_d["target"].isin(keep)]
    for r in e.itertuples():
        g.add_edge(int(r.source), int(r.target), weight=int(r.weight))
    btw = nx.betweenness_centrality(g, normalized=True) if len(g) else {}
    nx.set_node_attributes(g, btw, "betweenness")
    nx.set_node_attributes(g, dict(g.degree()), "degree")
    df = pd.DataFrame.from_dict(dict(g.nodes(data=True)), orient="index")
    df.index.name = "owner_cik"
    return g, df.reset_index().sort_values(["n_boards", "betweenness"], ascending=False)


# ---------------------------------------------------------------------------
# Charts
# ---------------------------------------------------------------------------
def chart_board_counts(directors: pd.DataFrame):
    counts = directors["n_boards"].value_counts().sort_index()
    fig, ax = plt.subplots(figsize=(7, 3.6), dpi=200)
    ax.bar(counts.index.astype(str), counts.values, color=ACCENT, width=0.6)
    for x, y in zip(counts.index.astype(str), counts.values):
        ax.text(x, y, f"{y:,}", ha="center", va="bottom", fontsize=8, color=TEXT)
    style_axes(ax)
    ax.grid(False)
    ax.set_xlabel("Boards held (within this company set)", color=MUTED, fontsize=9)
    ax.set_ylabel("People", color=MUTED, fontsize=9)
    ax.set_title("Most directors sit on one board; a small group links the network",
                 loc="left", fontsize=11, color=TEXT)
    fig.tight_layout()
    fig.savefig(config.FIGURES / "board_counts.png")
    plt.close(fig)


def chart_baseline(real: dict, base: pd.DataFrame):
    panels = [
        ("avg_clustering", "Average clustering"),
        ("same_sector_link_share", "Share of links within one sector"),
        ("largest_component_share", "Share of companies in the main cluster"),
    ]
    fig, axes = plt.subplots(1, 3, figsize=(11, 3.4), dpi=200)
    for ax, (k, title) in zip(axes, panels):
        ax.hist(base[k], bins=30, color=BASELINE, edgecolor="white", linewidth=0.5)
        ax.axvline(real[k], color=CONTRAST, linewidth=2)
        ymax = ax.get_ylim()[1]
        ax.text(real[k], ymax * 0.95, f" actual {real[k]:.2f}", color=TEXT,
                fontsize=8, va="top")
        style_axes(ax)
        ax.grid(False)
        ax.set_yticks([])
        ax.spines["left"].set_visible(False)
        ax.set_title(title, loc="left", fontsize=10, color=TEXT)
    fig.suptitle(f"Actual network (line) vs {len(base):,} random reshuffles of the same seats (gray)",
                 x=0.01, ha="left", fontsize=11, color=TEXT)
    fig.tight_layout()
    fig.savefig(config.FIGURES / "real_vs_random.png")
    plt.close(fig)


def chart_top_companies(cm: pd.DataFrame, n: int = 15):
    top = cm.head(n).iloc[::-1]
    fig, ax = plt.subplots(figsize=(7, 4.8), dpi=200)
    ax.barh(top["label"], top["betweenness"], color=ACCENT, height=0.6)
    for y, (v, d) in enumerate(zip(top["betweenness"], top["degree"])):
        ax.text(v, y, f"  {d} links", va="center", fontsize=8, color=MUTED)
    style_axes(ax)
    ax.set_xlabel("Betweenness centrality (share of shortest paths through the company)",
                  color=MUTED, fontsize=9)
    ax.set_title(f"The {n} companies that most often bridge the board network",
                 loc="left", fontsize=11, color=TEXT)
    fig.tight_layout()
    fig.savefig(config.FIGURES / "top_bridge_companies.png")
    plt.close(fig)


def chart_preview(g: nx.Graph):
    """Quick layout for a sanity check. The polished map is made in Gephi."""
    lcc = g.subgraph(max(nx.connected_components(g), key=len))
    pos = nx.spring_layout(lcc, seed=SEED, k=0.25, iterations=200)
    sectors = pd.Series(nx.get_node_attributes(lcc, "sector")).value_counts()
    top = list(sectors.index[: len(SECTOR_COLORS)])
    color = {s: c for s, c in zip(top, SECTOR_COLORS)}
    fig, ax = plt.subplots(figsize=(8, 8), dpi=200)
    nx.draw_networkx_edges(lcc, pos, ax=ax, width=0.3, edge_color="#cfcfcf")
    nx.draw_networkx_nodes(
        lcc, pos, ax=ax, node_size=[8 + 6 * lcc.degree(n) for n in lcc],
        node_color=[color.get(lcc.nodes[n]["sector"], OTHER) for n in lcc],
        edgecolors="white", linewidths=0.4,
    )
    handles = [plt.Line2D([], [], marker="o", ls="", color=c, label=s) for s, c in color.items()]
    handles.append(plt.Line2D([], [], marker="o", ls="", color=OTHER, label="Other sectors"))
    ax.legend(handles=handles, loc="lower left", fontsize=7, frameon=False)
    ax.set_title("Main cluster of the company network (preview; final map made in Gephi)",
                 loc="left", fontsize=11, color=TEXT)
    ax.axis("off")
    fig.tight_layout()
    fig.savefig(config.FIGURES / "network_preview.png")
    plt.close(fig)


# ---------------------------------------------------------------------------
def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=1000, help="random baseline runs")
    args = ap.parse_args()
    for d in (METRICS, config.FIGURES, config.GEPHI):
        d.mkdir(parents=True, exist_ok=True)

    seats, companies, directors, edges_c, edges_d = load()
    g = company_graph(companies, edges_c)
    sector = nx.get_node_attributes(g, "sector")

    real = network_stats(g, sector)
    print("Real network:", json.dumps({k: round(v, 3) for k, v in real.items()}))
    print(f"Random baseline ({args.runs} runs)...")
    base = random_baseline(seats, sector, args.runs)
    base.to_csv(METRICS / "baseline_runs.csv", index=False)

    cm, comms = company_metrics(g)
    cm.to_csv(METRICS / "company_metrics.csv", index=False)
    dg, dm = director_graph(directors, edges_d, seats, companies)
    dm.to_csv(METRICS / "director_metrics.csv", index=False)

    summary = {
        "window_quarters": config.QUARTERS,
        "active_months": config.ACTIVE_MONTHS,
        "people_found": int(len(directors)),
        "people_on_2plus_boards": int((directors["n_boards"] >= 2).sum()),
        "max_boards_one_person": int(directors["n_boards"].max()),
        "communities": len(comms),
        "modularity": round(nx.community.modularity(g, comms, weight="weight"), 4),
        "real_vs_random": compare(real, base),
    }
    (METRICS / "network_summary.json").write_text(json.dumps(summary, indent=2))
    print(json.dumps(summary, indent=2))

    nx.write_gexf(g, config.GEPHI / "company_network.gexf")
    nx.write_gexf(dg, config.GEPHI / "director_network.gexf")

    chart_board_counts(directors)
    chart_baseline(real, base)
    chart_top_companies(cm)
    chart_preview(g)
    print("Charts and Gephi files written.")


if __name__ == "__main__":
    main()
