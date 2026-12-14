-- One-mode projections of the bipartite table.

-- Company network: two companies are linked if they share a director.
-- Weight = number of shared directors.
CREATE OR REPLACE TABLE edge_company AS
SELECT
    a.issuer_cik AS source,
    b.issuer_cik AS target,
    count(*)     AS weight,
    string_agg(CAST(a.owner_cik AS VARCHAR), ';' ORDER BY a.owner_cik) AS shared_director_ciks
FROM board_seat a
JOIN board_seat b
  ON a.owner_cik = b.owner_cik
 AND a.issuer_cik < b.issuer_cik      -- each pair once, no self-loops
GROUP BY 1, 2;

-- Director network: two people are linked if they sit on a board together.
-- Weight = number of boards they share. Every board becomes a small clique,
-- so the interesting structure is in the people who bridge boards.
CREATE OR REPLACE TABLE edge_director AS
SELECT
    a.owner_cik  AS source,
    b.owner_cik  AS target,
    count(*)     AS weight
FROM board_seat a
JOIN board_seat b
  ON a.issuer_cik = b.issuer_cik
 AND a.owner_cik < b.owner_cik
GROUP BY 1, 2;
