"""Synthetic data shaped like the real inputs, so the pipeline can be tested offline.

Every company and person here is made up. The fixture deliberately includes
the cases the pipeline must handle:
- financial companies (must never reach disk after the pull)
- a fund filing as "director by deputization" (must be dropped as an entity)
- a director whose last filing is older than the 24-month window (departed)
- "Director,Officer" combined relationships and 10% owners who aren't directors
"""
from __future__ import annotations

import io
import random
import zipfile
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

SECTORS = ["Information Technology", "Health Care", "Industrials", "Energy",
           "Consumer Staples", "Utilities", "Materials", "Real Estate"]
QUARTER_START = {
    "2024q4": date(2024, 10, 1), "2025q1": date(2025, 1, 1), "2025q2": date(2025, 4, 1),
    "2025q3": date(2025, 7, 1), "2025q4": date(2025, 10, 1), "2026q1": date(2026, 1, 1),
    "2026q2": date(2026, 4, 1), "2026q3": date(2026, 7, 1),
}

SUB_COLS = ["ACCESSION_NUMBER", "FILING_DATE", "PERIOD_OF_REPORT", "DOCUMENT_TYPE",
            "ISSUERCIK", "ISSUERNAME", "ISSUERTRADINGSYMBOL"]
OWN_COLS = ["ACCESSION_NUMBER", "RPTOWNERCIK", "RPTOWNERNAME", "RPTOWNER_RELATIONSHIP",
            "RPTOWNER_TITLE", "RPTOWNER_TXT"]


def build(out_dir: Path, seed: int = 7) -> dict:
    rng = random.Random(seed)
    out_dir.mkdir(parents=True, exist_ok=True)

    # --- companies -------------------------------------------------------
    companies = []
    for i in range(60):
        companies.append({"Symbol": f"T{i:03d}", "Security": f"Test Company {i}",
                          "GICS Sector": SECTORS[i % len(SECTORS)],
                          "GICS Sub-Industry": "Test", "CIK": 100000 + i})
    fin_ciks = []
    for i in range(8):  # financials: must be excluded
        cik = 900000 + i
        fin_ciks.append(cik)
        companies.append({"Symbol": f"F{i:03d}", "Security": f"Test Lender {i}",
                          "GICS Sector": "Financials", "GICS Sub-Industry": "Test",
                          "CIK": cik})
    pd.DataFrame(companies).to_csv(out_dir / "sp500_fixture.csv", index=False)

    # --- board seats -------------------------------------------------------
    people = [(500000 + p, f"PERSON{p:04d} ALEX Q") for p in range(700)]
    seats: list[tuple[int, int]] = []
    pool = list(people)
    rng.shuffle(pool)
    for c in companies:
        for _ in range(rng.randint(7, 10)):
            seats.append((pool.pop()[0], c["CIK"]))
    # multi-board people: mostly within the same sector, to create structure
    by_sector: dict[str, list[int]] = {}
    for c in companies:
        by_sector.setdefault(c["GICS Sector"], []).append(c["CIK"])
    seated = [s[0] for s in seats]
    for owner in rng.sample(seated, 60):
        home = next(c for o, c in seats if o == owner)
        sect = next(c["GICS Sector"] for c in companies if c["CIK"] == home)
        choices = by_sector[sect] if rng.random() < 0.7 else [c["CIK"] for c in companies]
        other = rng.choice([c for c in choices if c != home])
        seats.append((owner, other))
    names = dict(people)

    # --- filings -----------------------------------------------------------
    subs, owns, acc = [], [], 0
    departed = (seats[0][0], seats[0][1])  # only files in 2024q4, very early
    for owner, cik in set(seats):
        quarters = list(QUARTER_START)
        if (owner, cik) == departed:
            picks = ["2024q4"]
        else:
            # sitting directors file at least once a year (annual grant)
            picks = {rng.choice(quarters[-4:])} | set(rng.sample(quarters, rng.randint(0, 2)))
        for q in picks:
            acc += 1
            day = QUARTER_START[q] + timedelta(days=rng.randint(0, 80))
            if (owner, cik) == departed:
                day = date(2024, 10, 1)
            rel = "Director,Officer" if rng.random() < 0.08 else "Director"
            subs.append((q, [f"0000-{acc:08d}", day.strftime("%d-%b-%Y").upper(), "",
                             rng.choice(["4", "4", "4", "3", "5"]), str(cik), f"ISSUER {cik}",
                             "X"]))
            owns.append((q, [f"0000-{acc:08d}", str(owner), names[owner], rel,
                             "Director", ""]))

    # an entity filing as director for a kept company, every quarter
    for q in QUARTER_START:
        acc += 1
        subs.append((q, [f"0000-{acc:08d}", "15-AUG-2026", "", "4", "100001",
                         "ISSUER 100001", "X"]))
        owns.append((q, [f"0000-{acc:08d}", "777777", "ACME CAPITAL PARTNERS LP",
                         "Director", "Director by deputization", ""]))
        # a 10% owner who is not a director
        acc += 1
        subs.append((q, [f"0000-{acc:08d}", "15-AUG-2026", "", "4", "100002",
                         "ISSUER 100002", "X"]))
        owns.append((q, [f"0000-{acc:08d}", "888888", "BIGHOLDER SAM", "TenPercentOwner",
                         "", ""]))

    for q in QUARTER_START:
        s = pd.DataFrame([r for qq, r in subs if qq == q], columns=SUB_COLS)
        o = pd.DataFrame([r for qq, r in owns if qq == q], columns=OWN_COLS)
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("SUBMISSION.tsv", s.to_csv(sep="\t", index=False))
            zf.writestr("REPORTINGOWNER.tsv", o.to_csv(sep="\t", index=False))
            zf.writestr("NONDERIV_TRANS.tsv", "ACCESSION_NUMBER\n")
        (out_dir / f"{q}_form345.zip").write_bytes(buf.getvalue())

    return {"fin_ciks": fin_ciks, "departed": departed, "seats": set(seats)}


if __name__ == "__main__":
    print(build(Path("tests/_fixture")))
