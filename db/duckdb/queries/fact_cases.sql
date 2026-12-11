-- Keep the behaviour cases as they stand once everything loaded is public.
INSERT INTO rg_fact.behavior_case SELECT * FROM rg_fact.behavior_cases(DATE '9999-12-31');
