"""Build the company universe: S&P 500 minus every financial company.

Steps
1. Read a public snapshot of S&P 500 constituents (ticker, name, GICS sector, CIK).
2. Look up each company's SIC code from EDGAR's submissions API.
3. Drop any company that is GICS Financials OR has a bank/lender SIC code
   (6000-6299 or 6712; see config.py).
4. Write only the kept companies to data/reference/. Excluded companies are
   reported as counts by reason, never by name, so no bank name lands on disk.

Usage
    python scripts/pull_universe.py                    # live pull
    python scripts/pull_universe.py --from-csv FILE    # use a saved list instead
The saved list needs columns: Symbol, Security, GICS Sector, GICS Sub-Industry, CIK.
"""
from __future__ import annotations

import argparse
import io
import json
import time
from datetime import date

import pandas as pd
import requests

import config

KEEP_COLS = {
    "Symbol": "ticker",
    "Security": "company",
    "GICS Sector": "gics_sector",
    "GICS Sub-Industry": "gics_sub_industry",
    "CIK": "cik",
}


def read_sp500_live() -> pd.DataFrame:
    # Wikipedia rejects requests without a descriptive User-Agent.
    resp = requests.get(
        config.SP500_SOURCE,
        headers={"User-Agent": "board-interlocks research script"},
        timeout=30,
    )
    resp.raise_for_status()
    tables = pd.read_html(io.StringIO(resp.text), attrs={"id": "constituents"})
    return tables[0]


def fetch_sic(ciks: list[int]) -> dict[int, int | None]:
    """One EDGAR submissions call per company (~500 calls, ~90 seconds)."""
    headers = config.sec_headers()
    out: dict[int, int | None] = {}
    for i, cik in enumerate(ciks, 1):
        url = config.SEC_SUBMISSIONS.format(cik=cik)
        try:
            r = requests.get(url, headers=headers, timeout=30)
            r.raise_for_status()
            sic = r.json().get("sic")
            out[cik] = int(sic) if sic not in (None, "") else None
        except (requests.RequestException, ValueError) as exc:
            print(f"  SIC lookup failed for CIK {cik}: {exc}")
            out[cik] = None
        if i % 50 == 0:
            print(f"  SIC codes: {i}/{len(ciks)}")
        time.sleep(config.SEC_SLEEP_SECONDS)
    return out


def apply_exclusion(df: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Split into kept companies and a count-only summary of what was dropped."""
    flags = df.apply(
        lambda r: config.is_financial(
            r["gics_sector"], None if pd.isna(r["sic"]) else int(r["sic"])
        ),
        axis=1,
    )
    df = df.assign(
        excluded=[f[0] for f in flags], reason=[f[1] for f in flags]
    )
    kept = df[~df["excluded"]].drop(columns=["excluded", "reason"])
    summary = {
        "constituents_in_snapshot": int(len(df)),
        "kept": int(len(kept)),
        "excluded_total": int(df["excluded"].sum()),
        "excluded_by_reason": df.loc[df["excluded"], "reason"].value_counts().to_dict(),
        "missing_sic_after_lookup": int(kept["sic"].isna().sum()),
        "rule": "drop if GICS sector == Financials OR SIC in 6000-6299 or 6712 "
        "(banks, lenders, brokers, bank holding companies)",
    }
    return kept, summary


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--from-csv", help="saved constituent list instead of a live pull")
    ap.add_argument("--skip-sic", action="store_true",
                    help="testing only: skip EDGAR SIC lookup (GICS filter still applies)")
    args = ap.parse_args()

    raw = pd.read_csv(args.from_csv) if args.from_csv else read_sp500_live()
    df = raw[list(KEEP_COLS)].rename(columns=KEEP_COLS)
    df["cik"] = pd.to_numeric(df["cik"], errors="coerce").astype("Int64")
    df = df.dropna(subset=["cik"]).drop_duplicates("cik")  # dual share classes
    print(f"Constituents with a CIK: {len(df)}")

    # GICS first, so we don't even look up SIC codes for obvious financials.
    gics_fin = df["gics_sector"].isin(config.EXCLUDED_GICS_SECTORS)
    to_lookup = [int(c) for c in df.loc[~gics_fin, "cik"]]
    sic = {} if args.skip_sic else fetch_sic(to_lookup)
    df["sic"] = df["cik"].map(lambda c: sic.get(int(c))).astype("Int64")

    kept, summary = apply_exclusion(df)
    stamp = date.today().strftime("%Y%m%d")
    summary["snapshot_date"] = stamp
    summary["source"] = args.from_csv or config.SP500_SOURCE

    config.REFERENCE.mkdir(parents=True, exist_ok=True)
    kept.sort_values("ticker").to_csv(config.REFERENCE / "universe.csv", index=False)
    (config.REFERENCE / "universe_summary.json").write_text(json.dumps(summary, indent=2))
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
