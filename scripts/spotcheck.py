"""Check the filing-based board lists against proxy statements for a sample of companies.

Proxy statements (DEF 14A) list the directors up for election, so they're the
best public record of who is on a board. This script:
1. Picks 20 companies at random (fixed seed), spread across sectors.
2. Downloads each company's most recent DEF 14A from EDGAR into
   data/raw/proxies/ (git-ignored).
3. For every director my data has for that company, checks whether their
   last name appears in the proxy text. That gives the share of my seats that
   the proxy confirms.
4. Writes docs/proxy_spotcheck.csv. The "in proxy, not in my data" column is
   filled by reading each proxy's nominee list, since pulling names out of
   free text reliably would need its own project.

Usage
    python scripts/spotcheck.py            # download + check
    python scripts/spotcheck.py --offline  # reuse proxies already downloaded
"""
from __future__ import annotations

import argparse
import html
import unicodedata
import re
import time

import pandas as pd
import requests

import config

N_SAMPLE = 20
PROXIES = config.RAW / "proxies"
OUT = config.ROOT / "docs" / "proxy_spotcheck.csv"


def sample_companies(companies: pd.DataFrame) -> pd.DataFrame:
    linked = companies[companies["n_directors_found"] > 0]
    # proportional to sector size, at least one per sector where possible
    return (linked.groupby("gics_sector", group_keys=False)
            .apply(lambda d: d.sample(max(1, round(N_SAMPLE * len(d) / len(linked))),
                                      random_state=42))
            .sample(frac=1, random_state=42).head(N_SAMPLE))


def latest_proxy(cik: int, headers: dict) -> tuple[str, str, str] | None:
    r = requests.get(config.SEC_SUBMISSIONS.format(cik=cik), headers=headers, timeout=30)
    r.raise_for_status()
    recent = r.json()["filings"]["recent"]
    for form, acc, doc, date in zip(recent["form"], recent["accessionNumber"],
                                    recent["primaryDocument"], recent["filingDate"]):
        if form == "DEF 14A":
            url = (f"https://www.sec.gov/Archives/edgar/data/{cik}/"
                   f"{acc.replace('-', '')}/{doc}")
            return url, date, acc
    return None


def fold(s: str) -> str:
    """Uppercase letters only: drops accents, apostrophes and spaces, so
    "O'Connell", "OConnell" and "Botín" vs "BOTIN" compare equal."""
    s = unicodedata.normalize("NFKD", s)
    return re.sub(r"[^A-Z]", "", s.encode("ascii", "ignore").decode().upper())


def proxy_text(path) -> str:
    raw = path.read_text(errors="ignore")
    return fold(html.unescape(re.sub(r"<[^>]+>", " ", raw)))


def last_name(raw_name: str) -> str:
    # SEC stores "LAST FIRST MIDDLE"; the first token is the surname
    return fold(raw_name.split()[0])


def name_in(raw_name: str, text: str) -> bool:
    """Surname match, or the filing's last name token (a maiden or second
    surname: the SEC has "Whiteford Grace Puma" where the proxy says
    "Grace Puma")."""
    if last_name(raw_name) in text:
        return True
    tail = fold(re.sub(r"/.*", "", raw_name).split()[-1])
    return len(tail) >= 4 and tail in text


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--offline", action="store_true")
    args = ap.parse_args()

    companies = pd.read_parquet(config.INTERIM / "dim_company.parquet")
    seats = pd.read_parquet(config.INTERIM / "board_seat.parquet")
    people = pd.read_parquet(config.INTERIM / "dim_director.parquet").set_index("owner_cik")
    sample = sample_companies(companies)
    PROXIES.mkdir(parents=True, exist_ok=True)
    headers = {} if args.offline else config.sec_headers()

    rows = []
    for c in sample.itertuples():
        path = PROXIES / f"{c.ticker}.htm"
        url = date = ""
        if not args.offline:
            found = latest_proxy(int(c.issuer_cik), headers)
            time.sleep(config.SEC_SLEEP_SECONDS)
            if not found:
                print(f"  {c.ticker}: no DEF 14A found")
                continue
            url, date, _ = found
            r = requests.get(url, headers=headers, timeout=60)
            r.raise_for_status()
            path.write_bytes(r.content)
            (PROXIES / f"{c.ticker}.url").write_text(f"{url}\n{date}\n")
            time.sleep(config.SEC_SLEEP_SECONDS)
        elif (PROXIES / f"{c.ticker}.url").exists():
            url, date = (PROXIES / f"{c.ticker}.url").read_text().split("\n")[:2]
        if not path.exists():
            continue

        text = proxy_text(path)
        mine = seats.loc[seats["issuer_cik"] == c.issuer_cik, "owner_cik"]
        names = [people.at[o, "owner_name_raw"] for o in mine]
        missing = [n for n in names if not name_in(n, text)]
        rows.append({
            "ticker": c.ticker, "company": c.company, "sector": c.gics_sector,
            "proxy_filing_date": date, "proxy_url": url,
            "directors_in_data": len(names),
            "confirmed_by_proxy": len(names) - len(missing),
            "in_data_not_in_proxy": "; ".join(missing),
            "directors_in_proxy": "", "in_proxy_not_in_data": "",
        })
        print(f"  {c.ticker}: {len(names) - len(missing)}/{len(names)} confirmed")

    df = pd.DataFrame(rows)
    df.to_csv(OUT, index=False)
    if len(df):
        rate = df["confirmed_by_proxy"].sum() / df["directors_in_data"].sum()
        print(f"Seats confirmed by the latest proxy: {rate:.1%} "
              f"({df['confirmed_by_proxy'].sum()}/{df['directors_in_data'].sum()})")


if __name__ == "__main__":
    main()
