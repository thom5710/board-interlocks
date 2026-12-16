"""Make the network map (Gephi Toolkit) and the interactive web page.

Gephi does the layout and the static image, the same way the Gephi app would,
but from code so the map can be rebuilt after every data refresh.

Steps
1. Download the Gephi Toolkit jar from Maven Central (once; checksum checked)
   and compile gephi/RenderNetwork.java.
2. Company network: color by GICS sector (top 7 sectors get colors, the rest
   gray), size by betweenness, label the top 25. Director network: color by
   number of boards, size by betweenness, label the top 20.
3. Add a title, legend and source line to the Gephi PNG (Gephi's preview has
   no legend).
4. Build docs/network/index.html (sigma.js) from the laid-out GEXF, with the
   directors behind each link, for GitHub Pages.

Needs Java 17+. On a Linux server without a display it runs Java under
xvfb-run, because Gephi's PNG export draws through Java's screen graphics.
"""
from __future__ import annotations

import hashlib
import json
import os
import platform
import shutil
import subprocess
import urllib.request
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import networkx as nx
import pandas as pd
from PIL import Image

import config

TOOLKIT_VERSION = "0.11.4"
TOOLKIT_URL = (f"https://repo1.maven.org/maven2/org/gephi/gephi-toolkit/{TOOLKIT_VERSION}/"
               f"gephi-toolkit-{TOOLKIT_VERSION}-all.jar")
TOOLKIT_SHA256 = "2a2f8226230965120d9c6037c93a97b685d976366bc959aab33912cf47365afa"
TOOLS = config.REPO / ".tools"            # git-ignored
WEB = config.ROOT / "docs" / "network"

SECTOR_COLORS = ["#257de0", "#f47230", "#00b894", "#f2a600",
                 "#ee7fac", "#008a17", "#6a4ce2"]
OTHER = "#b8b8b8"
# Sequential blues for "number of boards" (2, 3, 4+), light to dark.
BOARD_COLORS = {"2": "#9cc3f2", "3": "#257de0", "4": "#0d4f9e", "5": "#082f60", "6": "#082f60"}
TEXT, MUTED = "#191919", "#666666"


def toolkit() -> tuple[Path, Path]:
    TOOLS.mkdir(exist_ok=True)
    jar = TOOLS / f"gephi-toolkit-{TOOLKIT_VERSION}-all.jar"
    if not jar.exists():
        print(f"Downloading Gephi Toolkit {TOOLKIT_VERSION} (~85 MB)...")
        urllib.request.urlretrieve(TOOLKIT_URL, jar)
    if hashlib.sha256(jar.read_bytes()).hexdigest() != TOOLKIT_SHA256:
        jar.unlink()
        raise SystemExit("Gephi Toolkit checksum mismatch; deleted the download, try again.")
    classes = TOOLS / "classes"
    src = config.REPO / "gephi" / "RenderNetwork.java"
    if not (classes / "RenderNetwork.class").exists() or \
            src.stat().st_mtime > (classes / "RenderNetwork.class").stat().st_mtime:
        subprocess.run(["javac", "-proc:none", "-cp", str(jar), "-d", str(classes), str(src)],
                       check=True)
    return jar, classes


def run_gephi(jar, classes, gexf: Path, out: Path, color_attr, size_attr, top, palette: dict):
    cmd = ["java", "-cp", f"{jar}{os.pathsep}{classes}", "RenderNetwork", str(gexf), str(out),
           color_attr, size_attr, str(top), ";".join(f"{k}|{v}" for k, v in palette.items())]
    if platform.system() == "Linux" and not os.environ.get("DISPLAY") and shutil.which("xvfb-run"):
        cmd = ["xvfb-run", "-a"] + cmd
    res = subprocess.run(cmd, capture_output=True, text=True)
    for line in res.stdout.splitlines():
        print("  gephi:", line)
    if res.returncode != 0:
        print(res.stderr[-3000:])
        raise SystemExit("Gephi render failed")


def frame(png: Path, out: Path, title: str, subtitle: str, legend: list[tuple[str, str]],
          legend_title: str, source: str):
    """Put the Gephi image on a page with a title, legend and source line."""
    img = Image.open(png).convert("RGB")
    fig = plt.figure(figsize=(12, 13.2), dpi=200)
    ax_img = fig.add_axes([0.0, 0.06, 1.0, 0.84])
    ax_img.imshow(img)
    ax_img.axis("off")
    fig.text(0.03, 0.965, title, fontsize=18, color=TEXT, ha="left", va="top", weight="semibold")
    fig.text(0.03, 0.935, subtitle, fontsize=11, color=MUTED, ha="left", va="top")
    handles = [plt.Line2D([], [], marker="o", ls="", markersize=9, color=c, label=l)
               for l, c in legend]
    fig.legend(handles=handles, loc="lower left", bbox_to_anchor=(0.03, 0.06), frameon=False,
               fontsize=10, title=legend_title, title_fontsize=10, alignment="left")
    fig.text(0.03, 0.02, source, fontsize=9, color=MUTED, ha="left")
    fig.savefig(out)
    plt.close(fig)


def build_web(layout_gexf: Path, legend, window: str, stats: str):
    g = nx.read_gexf(layout_gexf)
    seats = pd.read_parquet(config.INTERIM / "board_seat.parquet")
    people = pd.read_parquet(config.INTERIM / "dim_director.parquet").set_index("owner_cik")
    tick = pd.read_parquet(config.INTERIM / "dim_company.parquet").set_index("issuer_cik")["ticker"]

    multi = seats[seats["owner_cik"].map(people["n_boards"]) >= 2]
    boards = multi.groupby("owner_cik")["issuer_cik"].apply(list)
    linkers: dict[str, list] = {}
    for owner, comps in boards.items():
        for c in comps:
            others = sorted(tick.get(o, str(o)) for o in comps if o != c)
            linkers.setdefault(str(c), []).append(
                {"name": people.at[owner, "director_name"], "others": others})
    for v in linkers.values():
        v.sort(key=lambda p: (-len(p["others"]), p["name"]))

    nodes = []
    for nid, d in g.nodes(data=True):
        viz = d.get("viz", {})
        pos, col = viz.get("position", {}), viz.get("color", {})
        nodes.append({
            "id": nid, "label": d.get("label", nid), "company": d.get("company", ""),
            "sector": d.get("sector", ""), "x": pos.get("x", 0), "y": pos.get("y", 0),
            "size": max(2.5, float(viz.get("size", 6)) / 4),
            "color": "#{:02x}{:02x}{:02x}".format(col.get("r", 184), col.get("g", 184), col.get("b", 184)),
        })
    edges = [{"s": u, "t": v, "w": int(d.get("weight", 1)), "size": 0.5 + 0.6 * int(d.get("weight", 1))}
             for u, v, d in g.edges(data=True)]
    data = {"nodes": nodes, "edges": edges, "legend": legend, "linkers": linkers}

    WEB.mkdir(parents=True, exist_ok=True)
    (WEB / "vendor").mkdir(exist_ok=True)
    for f in (config.REPO / "web" / "vendor").glob("*.js"):
        shutil.copy(f, WEB / "vendor" / f.name)
    html = (config.REPO / "web" / "template.html").read_text()
    html = (html.replace("__DATA__", json.dumps(data, separators=(",", ":")))
                .replace("__WINDOW__", window).replace("__STATS__", stats))
    (WEB / "index.html").write_text(html)
    print(f"Web page: {WEB / 'index.html'} ({len(nodes)} companies, {len(edges)} links)")


def main() -> None:
    jar, classes = toolkit()
    summary = json.loads((config.ROOT / "outputs/metrics/network_summary.json").read_text())
    rvr = summary["real_vs_random"]
    window = f"{config.QUARTERS[0].upper().replace('Q', ' Q')} to {config.QUARTERS[-1].upper().replace('Q', ' Q')}"

    # --- company network ---------------------------------------------------
    g = nx.read_gexf(config.GEPHI / "company_network.gexf")
    linked = [n for n in g if g.degree(n) > 0]
    sectors = pd.Series([g.nodes[n]["sector"] for n in linked]).value_counts()
    palette = dict(zip(sectors.index[: len(SECTOR_COLORS)], SECTOR_COLORS))
    legend = [[s, c] for s, c in palette.items()]
    if len(sectors) > len(SECTOR_COLORS):
        legend.append(["Other sectors", OTHER])

    out = config.GEPHI / "company_network"
    run_gephi(jar, classes, config.GEPHI / "company_network.gexf", out, "sector", "betweenness",
              25, palette)
    n_linked, n_all = len(linked), g.number_of_nodes()
    giant = max(nx.connected_components(g), key=len)
    frame(out.with_suffix(".png"), config.FIGURES / "network_gephi.png",
          "How S&P 500 companies are linked through shared directors",
          f"The main cluster: {len(giant)} of {n_all} non-financial companies, all reachable from each other "
          f"through shared directors. Dot size = betweenness. Labels: top 25.",
          [tuple(x) for x in legend], "GICS sector",
          f"Source: SEC Forms 3/4/5, {window}. Layout: Gephi ForceAtlas2 (LinLog).")

    # --- director network --------------------------------------------------
    dg = nx.read_gexf(config.GEPHI / "director_network.gexf")
    if dg.number_of_edges():
        dout = config.GEPHI / "director_network"
        run_gephi(jar, classes, config.GEPHI / "director_network.gexf", dout, "n_boards",
                  "betweenness", 20, BOARD_COLORS)
        counts = sorted({str(d["n_boards"]) for _, d in dg.nodes(data=True)}, key=int)
        frame(dout.with_suffix(".png"), config.FIGURES / "director_network_gephi.png",
              "The directors who connect the boards",
              f"{len(max(nx.connected_components(dg), key=len))} of the {dg.number_of_nodes()} people who sit on two or more "
              "of these boards (the main cluster). "
              "A line means they share a board. Labels: top 20 by betweenness.",
              [(f"{c} boards", BOARD_COLORS.get(c, "#082f60")) for c in counts], "Boards held",
              f"Source: SEC Forms 3/4/5, {window}. Layout: Gephi ForceAtlas2 (LinLog).")

    stats = (f"{n_linked} linked companies · {rvr['links']['real']:.0f} links · "
             f"{summary['people_on_2plus_boards']} people on 2+ boards")
    build_web(Path(str(out) + "_layout.gexf"), legend, window, stats)


if __name__ == "__main__":
    main()
