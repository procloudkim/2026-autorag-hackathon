-- Items whose value a correction changed: the answer must switch on the day the correction is published.
SELECT o.company, o.base_form, a.item_path, c.published_at AS corrected_on,
       o.document_id AS original_id, a.value_text AS original_text, c.document_id AS correction_id, b.value_text AS corrected_text
FROM rg_fact.document c
JOIN rg_fact.document o
  ON o.company = c.company AND o.base_form = c.base_form AND o.published_at = c.corrects_day
 AND o.corrects_day IS NULL AND o.published_at < c.published_at
JOIN rg_fact.fact a ON a.document_id = o.document_id AND a.row_key IS NULL
JOIN rg_fact.fact b ON b.document_id = c.document_id AND b.row_key IS NULL AND b.item_path = a.item_path
WHERE a.value_text <> b.value_text
  AND 1 = (SELECT count(*) FROM rg_fact.fact x WHERE x.document_id = o.document_id AND x.item_path = a.item_path)
  AND 1 = (SELECT count(*) FROM rg_fact.fact x WHERE x.document_id = c.document_id AND x.item_path = a.item_path)
  AND 1 = (SELECT count(*) FROM rg_fact.document n
           WHERE n.company = c.company AND n.base_form = c.base_form AND n.corrects_day = c.corrects_day)
ORDER BY ALL;
