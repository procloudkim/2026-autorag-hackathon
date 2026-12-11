-- shortcut: two same-form filings by one company on one day are both replaced by a correction naming that day; link by receipt number when a form states it.
-- Facts for one company and item that were public on the given day and not yet replaced by a correction.
SELECT d.document_id, d.company, d.form, d.published_at, d.source_url,
       f.table_no, f.row_no, f.item_path, f.row_key, f.column_name, f.value_text, f.value_number, f.value_day, f.unit, f.origin,
       (SELECT string_agg(x.detail, '; ') FROM rg_fact.check_failure x
        WHERE x.document_id = d.document_id AND starts_with(x.detail, f.item_path || ':')) AS check_note
FROM rg_fact.fact f
JOIN rg_fact.document d USING (document_id)
WHERE d.company = $company AND f.item_path = $item AND d.published_at <= $day
  AND ($form IS NULL OR d.base_form = $form)
  AND ($row_key IS NULL OR f.row_key = $row_key)
  AND ($column IS NULL OR f.column_name = $column)
  AND NOT EXISTS (
      SELECT 1 FROM rg_fact.document c
      WHERE c.company = d.company AND c.base_form = d.base_form
        AND c.corrects_day = coalesce(d.corrects_day, d.published_at)
        AND c.published_at <= $day
        AND (c.published_at, c.document_id) > (d.published_at, d.document_id))
ORDER BY d.published_at DESC, d.document_id DESC, f.table_no, f.row_no;
