-- Fails on a file built before cells recorded whether the source value was missing (fact_003).
SELECT source_missing FROM rg_fact.fact LIMIT 0;
