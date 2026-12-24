-- The names that already have a vector, so that an interrupted run goes on with the rest.
SELECT name FROM rg_fact.item_vector;
INSERT INTO rg_fact.item_vector VALUES (?, ?);
