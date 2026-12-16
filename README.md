# Board interlocks: how large U.S. companies are linked through shared directors

## 1. The question

How tightly are large U.S. non-financial companies linked through shared directors, which companies and people sit at the center of that web, and is it tighter than you'd expect by chance?

## 2. Data

| Source | Link | Pulled | Size |
|---|---|---|---|
| SEC Insider Transactions Data Sets (Forms 3, 4, 5), 2024 Q4 to 2026 Q3 | [sec.gov](https://www.sec.gov/data-research/sec-markets-data/insider-transactions-data-sets) | 2026-12-16 | 29,319 director filing rows kept from 8 quarterly zips (82 MB) |
| S&P 500 constituents (snapshot, used only to define the company set) | [Wikipedia list](https://en.wikipedia.org/wiki/List_of_S%26P_500_companies) | 2026-12-16 | 500 companies, 423 kept |
| EDGAR submissions API (SIC code per company) | [data.sec.gov](https://www.sec.gov/search-filings/edgar-application-programming-interfaces) | 2026-12-16 | one call per company |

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

The final network: 3,928 people holding 4,659 current seats on 421 company boards. 642 of those people sit on two or more boards, and they create all 797 links between companies.

1. **Boards stick to their own industry.** 32.5% of the links join two companies in the same sector. When I reshuffle the same seats at random, that share is 12.3% on average, and none of the 1,000 shuffles got above 17%. Real estate is the most inward-looking (39% of its links stay in real estate), then tech (29%). Utilities (3%) and communication companies (4%) almost never share a director with a company in their own sector.
2. **The network is less connected than chance would make it.** 34 companies (8.1%) share no director with any other company in the set, about three times the random rate of 2.8%. The main cluster holds 89% of the companies, against 97% in the shuffles. Utilities stand out: 7 of the 29 have no links at all, and as a group they average 2.2 links against 3.8 for the whole set. My guess is that regional utilities pick directors from their own state, and those people rarely sit on other S&P 500 boards.
3. **A few consumer and industrial names hold it together.** Target and Procter & Gamble each link to 13 other boards, and Target, Caterpillar, P&G and GE sit on the most shortest paths between other companies. On the people side, nobody sits on more than four of these boards, and the most central person is Wesley Bush, who sits on the boards of Cisco, Dow, GE and GM.

![Top bridge companies](outputs/figures/top_bridge_companies.png)

## 5. Chart

![Company network](outputs/figures/network_gephi.png)

**[Interactive version](https://thom5710.github.io/board-interlocks/network/)**: search for a company to see its links and the directors behind them. It uses the same Gephi layout and includes the small groups the static image leaves out.

![Director network](outputs/figures/director_network_gephi.png)

![Real vs random](outputs/figures/real_vs_random.png)

## 6. How to run it

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
export SEC_USER_AGENT="Your Name your.email@example.com"   # SEC requires this
make all        # builds the company list, pulls filings, builds and analyzes the network (about 10 minutes)
make test       # runs the whole pipeline on synthetic data, no network needed
```

`make render` then runs the Gephi Toolkit headless to lay out and draw the networks (needs Java 17+) and builds the web page in `docs/network/`. To work by hand instead, open `outputs/gephi/company_network_layout.gexf` in Gephi (the full laid-out network); `docs/gephi_steps.md` has the settings.

## 7. Limitations and what I'd do next

- **Filings lag reality.** A new director may not have filed yet, and someone who left up to 15 months ago can still count. The proxy spot-check puts a number on this: 233 of the 236 seats I have for 20 sampled companies show up in the company's latest proxy statement (98.7%). The other three are people who appear to have left the board.
- **Only directors who file.** Insider filings cover directors of the filing company. That is all U.S. public company directors, but not private company or nonprofit boards.
- **One index snapshot.** Companies that joined or left the S&P 500 during the window are treated by their status on the snapshot date.
- **Structure, not motive.** Interlocks can carry information and influence, but this project only maps them. It makes no claims about collusion or governance quality.
- **Next:** repeat the analysis on 2016 filings to see whether boards have become more or less connected, and add committee roles from proxies to see whether interlocks run through audit or compensation committees.
