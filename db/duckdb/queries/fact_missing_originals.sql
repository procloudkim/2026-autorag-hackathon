-- Corrections whose family holds no filing from the day they name: the filings to fetch.
SELECT DISTINCT c.document_id, c.base_form, c.corrects_day
FROM rg_fact.document c
WHERE c.corrects_day IS NOT NULL
  AND c.family_id IS NOT NULL
  AND NOT EXISTS (
      SELECT 1 FROM rg_fact.document o
      WHERE o.family_id = c.family_id AND o.published_at = c.corrects_day AND o.document_id <> c.document_id)
ORDER BY ALL;
