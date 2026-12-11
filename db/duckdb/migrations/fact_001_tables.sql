CREATE SCHEMA IF NOT EXISTS rg_fact;
CREATE TABLE IF NOT EXISTS rg_fact.document (
    document_id VARCHAR PRIMARY KEY, company VARCHAR, form VARCHAR, base_form VARCHAR,
    published_at DATE, corrects_day DATE, source_url VARCHAR,
    table_count INTEGER, row_count INTEGER, unread_row_count INTEGER, fact_count INTEGER,
    family_id VARCHAR,  -- a filing and every correction of it share one family
    first_day DATE,     -- the day the family's first version was filed
    corp_code VARCHAR   -- the regulator's company code: the name on a filing changes, this does not
);
CREATE TABLE IF NOT EXISTS rg_fact.fact (
    document_id VARCHAR, table_no INTEGER, row_no INTEGER, item_path VARCHAR, row_key VARCHAR, column_name VARCHAR,
    value_text VARCHAR, value_number DECIMAL(38, 6), value_day DATE, unit VARCHAR,
    origin VARCHAR  -- 'table': read by rules; 'proposal': pointed at by a model, confirmed by rules
);
CREATE TABLE IF NOT EXISTS rg_fact.check_failure (document_id VARCHAR, rule VARCHAR, item_path VARCHAR, detail VARCHAR);
CREATE TABLE IF NOT EXISTS rg_fact.behavior_case (
    document_id VARCHAR, company VARCHAR, decided_on DATE, published_at DATE, behavior VARCHAR, measure VARCHAR,
    value DOUBLE, form VARCHAR, source_url VARCHAR, corp_code VARCHAR
);
