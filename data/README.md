# Data

| Folder | What's there | Committed? |
|---|---|---|
| `raw/` | `insider_directors_<YYYYMMDD>.parquet`: director filings for universe companies only, plus a `.manifest.json` with the source URL and SHA-256 of every SEC zip read | No (rebuilt by `make pull`) |
| `interim/` | DuckDB outputs as parquet: `board_seat`, `edge_company`, `edge_director`, `dim_director`, `dim_company` | No (rebuilt by `make build`) |
| `reference/universe.csv` | The 423 companies in the set: ticker, name, GICS sector, CIK, SIC | Yes |
| `reference/universe_summary.json` | Snapshot date, source, and how many companies each exclusion test removed (counts only) | Yes |

The SEC zips are read in memory, and only the rows for companies in the set are saved. The manifest's checksums tie the results to the exact files the SEC served on the pull date.
