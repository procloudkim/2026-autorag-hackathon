-- shortcut: two same-form filings by one company on one day are both replaced by a correction naming that day; link by receipt number when a form states it.
-- Facts for one company and item that were public on the given day and not yet replaced by a correction.
SELECT d.document_id, d.company, d.form, d.published_at, d.source_url,
       f.table_no, f.row_no, f.item_path, f.row_key, f.column_name, f.value_text, f.value_number, f.value_day, f.unit
FROM rg_fact.fact f
JOIN rg_fact.document d USING (document_id)
WHERE d.company = $company AND f.item_path = $item AND d.published_at <= $day
  AND NOT EXISTS (
      SELECT 1 FROM rg_fact.document c
      WHERE c.company = d.company AND c.base_form = d.base_form
        AND c.corrects_day = coalesce(d.corrects_day, d.published_at)
        AND c.published_at <= $day
        AND (c.published_at, c.document_id) > (d.published_at, d.document_id))
ORDER BY d.published_at DESC, d.document_id DESC, f.table_no, f.row_no;
