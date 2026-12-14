# Data

| Folder | What's there | Committed? |
|---|---|---|
| `raw/` | `insider_directors_<YYYYMMDD>.parquet`: director filings for universe companies only, plus a `.manifest.json` with the source URL and SHA-256 of every SEC zip read | No (rebuilt by `make pull`) |
| `interim/` | DuckDB outputs as parquet: `board_seat`, `edge_company`, `edge_director`, `dim_director`, `dim_company` | No (rebuilt by `make build`) |
| `reference/universe.csv` | Non-financial S&P 500 companies: ticker, name, GICS sector, CIK, SIC | Yes |
| `reference/universe_summary.json` | Snapshot date, source, and how many companies each exclusion test removed (counts only) | Yes |

The SEC zips are read in memory and never saved. That keeps filings for banks and other excluded companies off disk entirely. The manifest's checksums tie the results to the exact files the SEC served on the pull date.
