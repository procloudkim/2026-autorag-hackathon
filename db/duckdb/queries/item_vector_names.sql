SELECT count(*) FROM rg_fact.item_vector WHERE name IN (SELECT unnest($names));
