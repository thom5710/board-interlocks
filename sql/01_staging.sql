-- Staging: one row per (filing, person, company) for directors of universe companies.
-- {raw_parquet} and {entity_pattern} are filled in by scripts/build_network.py.

CREATE OR REPLACE TABLE stg_director_filing AS
SELECT
    accession_number,
    filing_date,
    document_type,
    issuer_cik,
    owner_cik,
    owner_name,
    relationship,
    -- Directors who are also officers (e.g. CEO and board member) file as both.
    -- We keep them: a CEO sitting on another company's board is a real interlock.
    contains(upper(relationship), 'OFFICER') AS is_officer_too,
    -- Some funds file as "director by deputization". They aren't people.
    regexp_matches(upper(owner_name), '{entity_pattern}') AS looks_like_entity
FROM read_parquet('{raw_parquet}');

CREATE OR REPLACE TABLE stg_company AS
SELECT cik AS issuer_cik, ticker, company, gics_sector, gics_sub_industry, sic
FROM read_csv_auto('{universe_csv}');
