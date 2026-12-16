"""Shared settings for every script in this repo.

Keeping the window, paths and exclusion rule in one place means a reviewer can
check the choices that drive the results without reading every script.
"""
from __future__ import annotations

import os
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
# BOARD_ROOT lets the tests run the whole pipeline in a temporary folder.
ROOT = Path(os.environ.get("BOARD_ROOT", REPO))
RAW = ROOT / "data" / "raw"
INTERIM = ROOT / "data" / "interim"
REFERENCE = ROOT / "data" / "reference"
FIGURES = ROOT / "outputs" / "figures"
GEPHI = ROOT / "outputs" / "gephi"
SQL_DIR = REPO / "sql"
DB_PATH = ROOT / "board.duckdb"

# ---------------------------------------------------------------------------
# Time window: 8 quarters (24 months) of insider filings.
# Roll QUARTERS forward when the SEC posts a new quarter.
# ---------------------------------------------------------------------------
QUARTERS = [
    "2024q4",
    "2025q1", "2025q2", "2025q3", "2025q4",
    "2026q1", "2026q2", "2026q3",
]

# A seat counts as current if the person's latest filing for that company is
# within ACTIVE_MONTHS of the newest filing in the data. Directors usually get
# an annual stock grant, which triggers a Form 4 every year, so a sitting
# director should show up at least once every 12 months. 15 months adds a
# buffer for grant timing. (If this were 24, it would equal the whole pull
# window and filter nothing.) The proxy spot-check measures how well it works.
ACTIVE_MONTHS = 15

# ---------------------------------------------------------------------------
# Financial exclusion rule. I left banks and every other financial company out
# of this project. A company is dropped if EITHER test is true.
# Applied in memory, before anything is written to disk, so no file in this
# repo ever holds a bank's name.
# ---------------------------------------------------------------------------
EXCLUDED_GICS_SECTORS = {"Financials"}
# SIC backstop for banks and lenders that GICS might file elsewhere:
# 6000-6299 = depository institutions, credit, brokers and dealers;
# 6712 = bank holding companies. Insurance and real-estate SIC codes are left
# to GICS on purpose: the S&P's large health insurers carry SIC 6324 (health
# plans) and are Health Care companies, not financial institutions.
EXCLUDED_SIC_RANGES = [(6000, 6299), (6712, 6712)]


def is_financial(gics_sector: str | None, sic: int | None) -> tuple[bool, str]:
    """Return (excluded?, reason). Reason is logged as a count, never a name."""
    if gics_sector and gics_sector.strip() in EXCLUDED_GICS_SECTORS:
        return True, "gics_financials"
    if sic is not None and any(lo <= sic <= hi for lo, hi in EXCLUDED_SIC_RANGES):
        return True, "sic_bank_or_lender"
    return False, ""


# ---------------------------------------------------------------------------
# SEC access. EDGAR requires a User-Agent with a name and contact email.
# Read it from the environment so no personal email sits in public code.
# ---------------------------------------------------------------------------
def sec_headers() -> dict[str, str]:
    ua = os.environ.get("SEC_USER_AGENT")
    # Fallback: one line in ~/.sec_user_agent, so it works in any shell.
    agent_file = Path.home() / ".sec_user_agent"
    if not ua and agent_file.exists():
        ua = agent_file.read_text().strip()
    if not ua:
        raise SystemExit(
            'Set SEC_USER_AGENT first, e.g. export SEC_USER_AGENT="Jane Doe jane@example.com" '
            "(or put that text in ~/.sec_user_agent)"
        )
    return {"User-Agent": ua, "Accept-Encoding": "gzip, deflate"}


SEC_INSIDER_PAGE = (
    "https://www.sec.gov/data-research/sec-markets-data/insider-transactions-data-sets"
)
SEC_SUBMISSIONS = "https://data.sec.gov/submissions/CIK{cik:010d}.json"
SP500_SOURCE = "https://en.wikipedia.org/wiki/List_of_S%26P_500_companies"
# SEC fair-access limit is 10 requests/second; stay well under it.
SEC_SLEEP_SECONDS = 0.15

# Names that look like funds or firms rather than people. Some entities file
# as "director by deputization"; they are not individual board members.
ENTITY_PATTERN = (
    r"\b(LLC|L\.L\.C|LP|L\.P|FUND|CAPITAL|PARTNERS|HOLDINGS|INC|CORP|TRUST|"
    r"MANAGEMENT|ADVISORS|INVESTMENTS|GROUP|LTD|PLC|FOUNDATION)\b"
)
