"""Pull SEC insider filings (Forms 3, 4, 5) and keep only directors of universe companies.

Why these filings: every person who files gets a unique SEC ID (the reporting
owner CIK). That solves the name-matching problem ("Robert J. Smith" vs "Bob
Smith") that makes proxy-based board research slow and error-prone.

What it does, per quarter in config.QUARTERS
1. Finds the quarter's zip link on the SEC data set page (the folder in the URL
   changes between quarters, so we never build URLs by hand).
2. Downloads the zip into memory and records its SHA-256.
3. Reads two tables: SUBMISSION (issuer, form type, filing date) and
   REPORTINGOWNER (person, relationship), joined on ACCESSION_NUMBER.
4. Keeps rows where the issuer is in data/reference/universe.csv and the
   relationship includes DIRECTOR.
Only the filtered rows are written to disk. The zips are never saved, so no
file in this repo holds filings for banks or other excluded companies.

Usage
    python scripts/pull_insider.py                 # live pull
    python scripts/pull_insider.py --from-dir DIR  # read <quarter>_form345.zip files from DIR
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import re
import time
import zipfile
from datetime import date
from pathlib import Path

import pandas as pd
import requests

import config

VALID_FORMS = {"3", "3/A", "4", "4/A", "5", "5/A"}


def find_zip_links(headers: dict) -> dict[str, str]:
    """Map '2026q3' -> full URL, read from the SEC page itself."""
    html = requests.get(config.SEC_INSIDER_PAGE, headers=headers, timeout=60).text
    links = re.findall(r'href="([^"]*?(\d{4}q[1-4])_form345\.zip)"', html)
    return {
        q: (u if u.startswith("http") else "https://www.sec.gov" + u) for u, q in links
    }


def read_table(zf: zipfile.ZipFile, name: str, cols: list[str]) -> pd.DataFrame:
    member = next(m for m in zf.namelist() if m.upper().endswith(f"{name}.TSV"))
    with zf.open(member) as fh:
        return pd.read_csv(
            fh, sep="\t", dtype=str, usecols=cols, quoting=3, encoding="utf-8",
            on_bad_lines="warn",
        )


def filter_quarter(zip_bytes: bytes, quarter: str, universe_ciks: set[int]) -> pd.DataFrame:
    zf = zipfile.ZipFile(io.BytesIO(zip_bytes))
    sub = read_table(
        zf, "SUBMISSION",
        ["ACCESSION_NUMBER", "FILING_DATE", "DOCUMENT_TYPE", "ISSUERCIK", "ISSUERTRADINGSYMBOL"],
    )
    own = read_table(
        zf, "REPORTINGOWNER",
        ["ACCESSION_NUMBER", "RPTOWNERCIK", "RPTOWNERNAME", "RPTOWNER_RELATIONSHIP", "RPTOWNER_TITLE"],
    )
    # Filter the issuer side first: this is where every excluded company drops out.
    sub["issuer_cik"] = pd.to_numeric(sub["ISSUERCIK"], errors="coerce")
    sub = sub[sub["issuer_cik"].isin(universe_ciks) & sub["DOCUMENT_TYPE"].isin(VALID_FORMS)]

    # The relationship field can hold more than one role, e.g. "Director,Officer".
    own = own[own["RPTOWNER_RELATIONSHIP"].str.contains("DIRECTOR", case=False, na=False)]

    df = sub.merge(own, on="ACCESSION_NUMBER", how="inner")
    out = pd.DataFrame({
        "accession_number": df["ACCESSION_NUMBER"],
        "quarter": quarter,
        "filing_date": pd.to_datetime(df["FILING_DATE"], format="%d-%b-%Y", errors="coerce"),
        "document_type": df["DOCUMENT_TYPE"],
        "issuer_cik": df["issuer_cik"].astype("int64"),
        "issuer_ticker": df["ISSUERTRADINGSYMBOL"],
        "owner_cik": pd.to_numeric(df["RPTOWNERCIK"], errors="coerce").astype("Int64"),
        "owner_name": df["RPTOWNERNAME"].str.strip(),
        "relationship": df["RPTOWNER_RELATIONSHIP"],
        "owner_title": df["RPTOWNER_TITLE"],
    })
    return out.dropna(subset=["owner_cik", "filing_date"])


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--from-dir", help="folder of <quarter>_form345.zip files (offline/testing)")
    args = ap.parse_args()

    universe = pd.read_csv(config.REFERENCE / "universe.csv")
    universe_ciks = set(universe["cik"].astype(int))
    print(f"Universe: {len(universe_ciks)} non-financial companies")

    if args.from_dir:
        links, headers = {}, {}
    else:
        headers = config.sec_headers()
        links = find_zip_links(headers)

    frames, manifest = [], {"pulled": date.today().isoformat(), "quarters": {}}
    for q in config.QUARTERS:
        if args.from_dir:
            path = Path(args.from_dir) / f"{q}_form345.zip"
            if not path.exists():
                print(f"  {q}: not found in {args.from_dir}, skipping")
                continue
            data, source = path.read_bytes(), str(path)
        else:
            if q not in links:
                print(f"  {q}: not posted on the SEC page yet, skipping")
                continue
            resp = requests.get(links[q], headers=headers, timeout=300)
            resp.raise_for_status()
            data, source = resp.content, links[q]
            time.sleep(config.SEC_SLEEP_SECONDS)

        part = filter_quarter(data, q, universe_ciks)
        manifest["quarters"][q] = {
            "source": source,
            "zip_sha256": hashlib.sha256(data).hexdigest(),
            "zip_bytes": len(data),
            "director_rows_kept": int(len(part)),
        }
        print(f"  {q}: {len(part):,} director filing rows kept")
        frames.append(part)

    if not frames:
        raise SystemExit("No quarters loaded.")
    df = pd.concat(frames, ignore_index=True).drop_duplicates(
        ["accession_number", "owner_cik", "issuer_cik"]
    )

    config.RAW.mkdir(parents=True, exist_ok=True)
    stamp = date.today().strftime("%Y%m%d")
    out = config.RAW / f"insider_directors_{stamp}.parquet"
    df.to_parquet(out, index=False)
    manifest["output"] = out.name
    manifest["output_sha256"] = hashlib.sha256(out.read_bytes()).hexdigest()
    manifest["rows"] = int(len(df))
    (config.RAW / f"insider_directors_{stamp}.manifest.json").write_text(
        json.dumps(manifest, indent=2)
    )
    print(f"Wrote {out.name}: {len(df):,} rows, "
          f"{df['owner_cik'].nunique():,} people, {df['issuer_cik'].nunique():,} companies")


if __name__ == "__main__":
    main()
