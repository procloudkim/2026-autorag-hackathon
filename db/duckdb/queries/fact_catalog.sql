-- The items one company had standing on the given day: what a question may be connected to.
SELECT DISTINCT d.document_id, d.published_at, d.corp_code, d.reporter, d.base_form, f.item_path, f.row_key, f.column_name
FROM standing d
LEFT JOIN rg_fact.fact f USING (document_id)
ORDER BY d.published_at DESC, d.document_id DESC, f.item_path, f.row_key, f.column_name;
