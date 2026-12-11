-- Facts for one company and item from the filings that stood on the given day.
SELECT d.document_id, d.company, d.form, d.base_form, d.published_at, d.source_url,
       f.table_no, f.row_no, f.item_path, f.row_key, f.column_name, f.value_text, f.value_number, f.value_day, f.unit, f.origin,
       (SELECT string_agg(x.detail, '; ') FROM rg_fact.check_failure x
        WHERE x.document_id = d.document_id AND x.item_path = f.item_path AND f.item_path <> '') AS check_note
FROM rg_fact.standing_documents($day) d
JOIN rg_fact.fact f USING (document_id)
WHERE d.company = $company AND f.item_path = $item
  AND ($form IS NULL OR d.base_form = $form)
  AND ($row_key IS NULL OR f.row_key = $row_key)
  AND ($column IS NULL OR f.column_name = $column)
ORDER BY d.published_at DESC, d.document_id DESC, f.table_no, f.row_no;
