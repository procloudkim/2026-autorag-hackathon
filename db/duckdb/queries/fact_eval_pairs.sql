-- Items whose value changed between two consecutive versions of a filing: the answer must switch on the later one's day.
WITH versions AS (
    SELECT d.*, lag(d.document_id) OVER (PARTITION BY d.family_id ORDER BY d.published_at, d.document_id) AS previous_id,
           count(*) OVER (PARTITION BY d.family_id, d.published_at) AS same_day
    FROM rg_fact.document d
    WHERE d.family_id IS NOT NULL
)
SELECT earlier.company AS original_company, later.company, later.base_form, a.item_path, later.published_at AS corrected_on,
       earlier.document_id AS original_id, a.value_text AS original_text,
       later.document_id AS correction_id, b.value_text AS corrected_text
FROM versions later
JOIN versions earlier ON earlier.document_id = later.previous_id AND earlier.published_at < later.published_at
JOIN rg_fact.fact a ON a.document_id = earlier.document_id AND a.row_key IS NULL AND a.item_path <> ''
JOIN rg_fact.fact b ON b.document_id = later.document_id AND b.row_key IS NULL AND b.item_path = a.item_path
WHERE a.value_text <> b.value_text AND later.same_day = 1
  AND 1 = (SELECT count(*) FROM rg_fact.fact x WHERE x.document_id = earlier.document_id AND x.item_path = a.item_path)
  AND 1 = (SELECT count(*) FROM rg_fact.fact x WHERE x.document_id = later.document_id AND x.item_path = a.item_path)
ORDER BY ALL;
