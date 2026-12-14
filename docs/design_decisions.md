# Design decisions

Notes on the choices behind this project, mostly so I remember why I did things the way I did.

## Insider filings instead of proxy statements

The usual way to study board interlocks is to read proxy statements and match names across companies. Name matching is where that goes wrong: "Robert J. Smith" and "Bob Smith" may or may not be the same person. Directors of public companies file Forms 3, 4 and 5 with the SEC, and every filer has a permanent SEC ID. Joining on that ID removes the matching problem. I still checked 20 boards against their latest proxies to see how close the filings get (`proxy_spotcheck.csv`).

## Which seats count as current

Directors get a stock grant every year, and each grant means a Form 4. So a sitting director should show up at least once a year. I count a seat if the person's latest filing for that company is within 15 months of the newest filing in the data: a year plus some slack for when grants land. My first plan was 24 months, but I'm pulling exactly 24 months of filings, so that rule would never drop anyone.

## Leaving out financial companies

I left out banks and the rest of the financial sector. A company is out if it's in the GICS Financials sector or has a SIC code from 6000 to 6799. Using both tests catches cases where one of them is out of date. REITs and real estate companies stay in because they aren't financial institutions. The filter runs before anything is saved, and the repo only keeps counts of what was removed, not names. That still leaves about 430 companies.

## The random baseline

Big boards create more links just by being big, so raw link counts don't say much on their own. I shuffle who sits on which board 1,000 times while keeping each person's number of seats and each board's size the same (a bipartite configuration model). If the real network looks different from all 1,000 shuffles, the pattern comes from who gets picked for boards, not from board sizes.

## Unweighted betweenness

An edge weight here means two companies share more directors, so a heavier edge is a closer tie. Betweenness reads weights as distances, which would treat close ties as far apart. I left weights out of betweenness and used them for layout and community detection instead.

## Louvain communities

Louvain is what Gephi's Modularity tool runs, so the Python numbers and the Gephi colors should line up. A fixed seed keeps the results the same from run to run.

## DuckDB without dbt

The whole transform is three SQL files. DuckDB runs them from a single local file with no server, so anyone can clone the repo and rerun it. dbt would have added setup without adding much at this size.

## Testing without real data

`tests/make_fixture.py` builds fake companies and people that include each tricky case: financial companies, a fund that files as a director, a director who left, and a large shareholder who isn't on the board. The tests run the full pipeline on that data and recompute the company links by hand to check the SQL.
