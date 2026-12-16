# Board interlocks: how large U.S. companies are linked through shared directors

## 1. The question

How tightly are large U.S. non-financial companies linked through shared directors, which companies and people sit at the center of that web, and is it tighter than you'd expect by chance?

## 2. Data

| Source | Link | Pulled | Size |
|---|---|---|---|
| SEC Insider Transactions Data Sets (Forms 3, 4, 5), 2024 Q4 to 2026 Q3 | [sec.gov](https://www.sec.gov/data-research/sec-markets-data/insider-transactions-data-sets) | _YYYY-MM-DD_ | _N_ director filings kept from 8 quarterly zips (~80 MB) |
| S&P 500 constituents (snapshot, used only to define the company set) | [Wikipedia list](https://en.wikipedia.org/wiki/List_of_S%26P_500_companies) | _YYYY-MM-DD_ | ~500 companies, _N_ kept |
| EDGAR submissions API (SIC code per company) | [data.sec.gov](https://www.sec.gov/search-filings/edgar-application-programming-interfaces) | _YYYY-MM-DD_ | one call per company |

**Left out on purpose:** banks and every other financial company. A company is dropped if its GICS sector is Financials or its SIC code marks it as a bank, lender or broker (6000 to 6299, or 6712 for bank holding companies). The filter runs in memory before anything is saved, so no file in this repo names a bank. See `data/reference/universe_summary.json` for counts.

## 3. Approach

1. **Company set.** S&P 500 minus financials (`scripts/pull_universe.py`).
2. **Who sits on which board.** SEC insider filings, keeping people who filed as a director (`scripts/pull_insider.py`). I used these instead of parsing proxy statements because every filer has a unique SEC ID, which removes the name-matching problem ("Robert J. Smith" vs. "Bob Smith").
3. **Current seats only.** A seat counts if the person's latest filing for that company is within 15 months of the newest filing in the data. Directors get an annual stock grant, so sitting directors file at least once a year.
4. **Networks in DuckDB** (`sql/`). A person-by-company table, then two projections: companies linked by shared directors, and people linked by shared boards.
5. **Metrics and a random baseline** (`scripts/analyze.py`). Degree, betweenness, eigenvector centrality and Louvain communities, plus 1,000 random reshuffles that keep every person's number of boards and every board's size. If the real network differs from all 1,000 shuffles, the pattern isn't just a side effect of board sizes.
6. **Gephi** for the layout, community colors and the interactive web version (`docs/gephi_steps.md`).
7. **Spot-check** of 20 boards against their latest proxy statements (`docs/proxy_spotcheck.csv`).

I wrote up the reasoning behind each of these choices in `docs/design_decisions.md`.

## 4. Three key findings

_To be written from the real run. Candidates: share of companies in the main cluster vs. random; how far same-sector linking exceeds chance; how few people create most of the links._

1. ...
2. ...
3. ...

## 5. Chart

![Company network](outputs/figures/network_gephi.png)

_Interactive version: link to the Gephi web export._

![Real vs random](outputs/figures/real_vs_random.png)

## 6. How to run it

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
export SEC_USER_AGENT="Your Name your.email@example.com"   # SEC requires this
make all        # builds the company list, pulls filings, builds and analyzes the network (about 10 minutes)
make test       # runs the whole pipeline on synthetic data, no network needed
```

Then open `outputs/gephi/company_network.gexf` in Gephi and follow `docs/gephi_steps.md`.

## 7. Limitations and what I'd do next

- **Filings lag reality.** A new director may not have filed yet, and someone who left up to 15 months ago can still count. The proxy spot-check puts a number on this: _X of Y seats matched_.
- **Only directors who file.** Insider filings cover directors of the filing company. That is all U.S. public company directors, but not private company or nonprofit boards.
- **One index snapshot.** Companies that joined or left the S&P 500 during the window are treated by their status on the snapshot date.
- **Structure, not motive.** Interlocks can carry information and influence, but this project only maps them. It makes no claims about collusion or governance quality.
- **Next:** repeat the analysis on 2016 filings to see whether boards have become more or less connected, and add committee roles from proxies to see whether interlocks run through audit or compensation committees.
