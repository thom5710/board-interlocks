-- Bipartite table: the core of the project. One row per person per board.
-- A seat counts if the person filed as a director for that company within
-- {active_months} months of the latest filing in the data ("last seen" rule).

CREATE OR REPLACE TABLE window_bounds AS
SELECT max(filing_date) AS window_end,
       max(filing_date) - INTERVAL {active_months} MONTH AS window_start
FROM stg_director_filing;

CREATE OR REPLACE TABLE board_seat AS
SELECT
    f.owner_cik,
    f.issuer_cik,
    min(f.filing_date)          AS first_seen,
    max(f.filing_date)          AS last_seen,
    count(*)                    AS n_filings,
    bool_or(f.is_officer_too)   AS is_officer_too
FROM stg_director_filing f
JOIN stg_company c USING (issuer_cik)
WHERE NOT f.looks_like_entity
GROUP BY 1, 2
HAVING max(f.filing_date) >= (SELECT window_start FROM window_bounds);

-- People: most recent spelling of the name wins (the CIK is the real key).
CREATE OR REPLACE TABLE dim_director AS
WITH latest_name AS (
    SELECT owner_cik, arg_max(owner_name, filing_date) AS owner_name_raw
    FROM stg_director_filing
    GROUP BY 1
)
SELECT s.owner_cik,
       n.owner_name_raw,
       count(*)                  AS n_boards,
       bool_or(s.is_officer_too) AS is_officer_somewhere
FROM board_seat s JOIN latest_name n USING (owner_cik)
GROUP BY 1, 2;

CREATE OR REPLACE TABLE dim_company AS
SELECT c.*,
       count(s.owner_cik)                                   AS n_directors_found,
       count(s.owner_cik) FILTER (WHERE d.n_boards >= 2)    AS n_interlocking_directors
FROM stg_company c
LEFT JOIN board_seat s USING (issuer_cik)
LEFT JOIN dim_director d USING (owner_cik)
GROUP BY ALL;
