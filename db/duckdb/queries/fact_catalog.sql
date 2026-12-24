-- The items one company had standing on the given day, with the kind of value each has: what a question may be connected to.
SELECT d.document_id, d.published_at, d.corp_code, d.reporter, d.base_form, f.item_path, f.row_key, f.column_name,
       bool_or(f.value_number IS NOT NULL) AS has_number, bool_or(f.value_day IS NOT NULL) AS has_day
FROM standing d
LEFT JOIN rg_fact.fact f USING (document_id)
GROUP BY ALL
ORDER BY d.published_at DESC, d.document_id DESC, f.item_path, f.row_key, f.column_name;
