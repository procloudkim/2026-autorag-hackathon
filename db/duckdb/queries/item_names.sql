-- Every item that a question can be connected to, once.
SELECT DISTINCT d.base_form, f.item_path, f.row_key, f.column_name
FROM rg_fact.fact f
JOIN rg_fact.document d USING (document_id);
