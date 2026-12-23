INSERT INTO rg_fact.document (document_id, company, form, base_form, published_at, corrects_day, source_url,
                              table_count, row_count, unread_row_count, fact_count, corp_code)
VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
INSERT INTO rg_fact.fact (document_id, table_no, row_no, item_path, row_key, column_name, value_text, value_number,
                          value_day, unit, origin, note, source_missing)
VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
INSERT INTO rg_fact.check_failure (document_id, rule, item_path, detail) VALUES (?, ?, ?, ?);
