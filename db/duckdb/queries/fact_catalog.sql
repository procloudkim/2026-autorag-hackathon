-- The items one company had public on the given day: what a question may be connected to.
SELECT DISTINCT d.base_form, f.item_path, f.row_key, f.column_name
FROM rg_fact.fact f
JOIN rg_fact.document d USING (document_id)
WHERE d.company = $company AND d.published_at <= $day
  AND NOT EXISTS (
      SELECT 1 FROM rg_fact.document c
      WHERE c.company = d.company AND c.base_form = d.base_form
        AND c.corrects_day = coalesce(d.corrects_day, d.published_at)
        AND c.published_at <= $day
        AND (c.published_at, c.document_id) > (d.published_at, d.document_id))
ORDER BY ALL;
