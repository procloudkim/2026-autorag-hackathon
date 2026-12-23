-- A repeatable sample of typed facts to turn into questions.
SELECT d.document_id, d.company, d.base_form, d.published_at, f.item_path, f.row_key, f.column_name, f.value_text
FROM rg_fact.fact f
JOIN rg_fact.document d USING (document_id)
WHERE d.family_id IS NOT NULL AND (f.value_number IS NOT NULL OR f.value_day IS NOT NULL)
ORDER BY md5(concat_ws('/', d.document_id, f.table_no, f.row_no, f.column_name))
LIMIT $size;
