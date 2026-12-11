-- Corrections whose original filing is not loaded: the filings to fetch so the correction has something to replace.
SELECT DISTINCT c.document_id, c.base_form, c.corrects_day
FROM rg_fact.document c
WHERE c.corrects_day IS NOT NULL
  AND NOT EXISTS (
      SELECT 1 FROM rg_fact.document o
      WHERE o.company = c.company AND o.base_form = c.base_form AND o.published_at = c.corrects_day
        AND o.document_id <> c.document_id)
ORDER BY ALL;
