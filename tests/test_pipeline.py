"""End-to-end test on synthetic data: universe -> pull -> build -> analyze.

Runs each script as a subprocess with BOARD_ROOT pointed at a temp folder, so
it exercises the real code paths without touching the network or real data.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from itertools import combinations
from pathlib import Path

import duckdb
import pandas as pd
import pytest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))
sys.path.insert(0, str(REPO / "tests"))

import config  # noqa: E402
import make_fixture  # noqa: E402


# ---------------------------------------------------------------------------
# Unit tests: the exclusion rule
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("gics,sic,excluded", [
    ("Financials", None, True),          # GICS alone is enough
    ("Industrials", 6022, True),         # state commercial bank SIC
    ("Industrials", 6712, True),         # bank holding company SIC
    ("Information Technology", 6199, True),  # finance services SIC
    ("Real Estate", 6798, False),        # REITs are not financial institutions
    ("Real Estate", 6512, False),        # property operators
    ("Health Care", 6324, False),        # health plans are Health Care, not lenders
    ("Health Care", 2834, False),
    ("Utilities", None, False),
])
def test_is_financial(gics, sic, excluded):
    assert config.is_financial(gics, sic)[0] is excluded


def test_display_name():
    from build_network import display_name
    assert display_name("SMITH JOHN A") == "John A Smith"
    assert display_name("DOE JANE JR") == "Jane Doe Jr"


# ---------------------------------------------------------------------------
# End-to-end
# ---------------------------------------------------------------------------
@pytest.fixture(scope="module")
def pipeline(tmp_path_factory):
    root = tmp_path_factory.mktemp("run")
    fx = make_fixture.build(root / "fixture")
    env = {**os.environ, "BOARD_ROOT": str(root)}

    def run(*args):
        subprocess.run([sys.executable, *args], cwd=REPO, env=env, check=True)

    run("scripts/pull_universe.py", "--from-csv", str(root / "fixture" / "sp500_fixture.csv"),
        "--skip-sic")
    run("scripts/pull_insider.py", "--from-dir", str(root / "fixture"))
    run("scripts/build_network.py")
    run("scripts/analyze.py", "--runs", "50")
    return root, fx


def test_no_financial_company_on_disk(pipeline):
    root, fx = pipeline
    universe = pd.read_csv(root / "data/reference/universe.csv")
    assert not set(universe["cik"]) & set(fx["fin_ciks"])
    assert "Test Lender" not in (root / "data/reference/universe.csv").read_text()
    raw = pd.read_parquet(next((root / "data/raw").glob("*.parquet")))
    assert not set(raw["issuer_cik"]) & set(fx["fin_ciks"])
    summary = json.loads((root / "data/reference/universe_summary.json").read_text())
    assert summary["excluded_total"] == 8


def test_only_directors_pulled(pipeline):
    root, _ = pipeline
    raw = pd.read_parquet(next((root / "data/raw").glob("*.parquet")))
    assert raw["relationship"].str.contains("DIRECTOR", case=False).all()
    assert 888888 not in set(raw["owner_cik"])  # the 10% owner


def test_entities_and_departed_dropped(pipeline):
    root, fx = pipeline
    seats = pd.read_parquet(root / "data/interim/board_seat.parquet")
    assert 777777 not in set(seats["owner_cik"])
    departed = fx["departed"]
    assert not ((seats["owner_cik"] == departed[0]) & (seats["issuer_cik"] == departed[1])).any()


def test_seats_match_fixture(pipeline):
    root, fx = pipeline
    seats = pd.read_parquet(root / "data/interim/board_seat.parquet")
    got = set(zip(seats["owner_cik"].astype(int), seats["issuer_cik"].astype(int)))
    expected = {s for s in fx["seats"] if s[1] not in fx["fin_ciks"] and s != fx["departed"]}
    assert got == expected


def test_company_projection_is_correct(pipeline):
    """Recompute company links by hand from the seats and compare to the SQL."""
    root, _ = pipeline
    seats = pd.read_parquet(root / "data/interim/board_seat.parquet")
    manual: dict[tuple[int, int], int] = {}
    for _, grp in seats.groupby("owner_cik"):
        for a, b in combinations(sorted(grp["issuer_cik"].astype(int)), 2):
            manual[(a, b)] = manual.get((a, b), 0) + 1
    edges = pd.read_parquet(root / "data/interim/edge_company.parquet")
    sql = {(int(r.source), int(r.target)): int(r.weight) for r in edges.itertuples()}
    assert sql == manual and len(sql) > 0


def test_outputs_exist(pipeline):
    root, _ = pipeline
    for f in ["outputs/metrics/network_summary.json", "outputs/metrics/company_metrics.csv",
              "outputs/metrics/director_metrics.csv", "outputs/gephi/company_network.gexf",
              "outputs/gephi/director_network.gexf", "outputs/figures/real_vs_random.png",
              "outputs/figures/board_counts.png", "outputs/figures/top_bridge_companies.png",
              "outputs/figures/network_preview.png"]:
        assert (root / f).exists(), f
    s = json.loads((root / "outputs/metrics/network_summary.json").read_text())
    # the fixture builds same-sector interlocks on purpose; the baseline should see it
    assert s["real_vs_random"]["same_sector_link_share"]["ratio_real_to_random"] > 1.5
