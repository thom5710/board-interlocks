# Data dictionary

## board_seat (the bipartite table; grain: one person on one board)
| Column | Meaning |
|---|---|
| owner_cik | SEC ID of the person (unique per filer; the join key that replaces name matching) |
| issuer_cik | SEC ID of the company |
| first_seen / last_seen | Earliest and latest director filing in the pulled window |
| n_filings | Number of director filings for this seat |
| is_officer_too | Person also filed as an officer of this company (e.g. CEO who sits on the board) |

## dim_director (grain: one person)
| Column | Meaning |
|---|---|
| owner_cik | SEC ID |
| owner_name_raw | Name as filed, most recent spelling ("LAST FIRST MIDDLE") |
| director_name | Display version ("First Middle Last"); imperfect for compound surnames |
| n_boards | Current seats within this company set |
| is_officer_somewhere | Officer at one or more of their companies |

## dim_company (grain: one company)
Universe columns (ticker, company, gics_sector, gics_sub_industry, sic) plus `n_directors_found` and `n_interlocking_directors` (directors who also sit on another board in the set).

## edge_company (grain: one pair of companies)
`source`, `target` (issuer CIKs, source < target), `weight` = shared directors, `shared_director_ciks` = their SEC IDs separated by `;`.

## edge_director (grain: one pair of people)
`source`, `target` (owner CIKs, source < target), `weight` = boards they share.

## outputs/metrics
- `company_metrics.csv`: degree, weighted_degree, betweenness, eigenvector (0 outside the main cluster), community.
- `director_metrics.csv`: people on 2+ boards, their boards (tickers), degree and betweenness in the director network.
- `network_summary.json`: whole-network numbers, real vs. random (mean, SD, ratio, z-score, empirical p).
- `baseline_runs.csv`: every random run, so anyone can recheck the comparison.
