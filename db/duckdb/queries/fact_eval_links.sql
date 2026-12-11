-- An independent look at the links: what a correction writes under 정정전 next to what the version before it states.
WITH versions AS (
    SELECT d.*, lag(d.document_id) OVER (PARTITION BY d.family_id ORDER BY d.published_at, d.document_id) AS previous_id,
           count(*) OVER (PARTITION BY d.family_id, d.published_at) AS same_day
    FROM rg_fact.document d
)
SELECT earlier.document_id AS earlier_id, later.document_id AS later_id, b.row_key AS item,
       b.value_text AS stated_before, b.value_number AS stated_number, b.value_day AS stated_day,
       a.value_text AS earlier_text, a.value_number AS earlier_number, a.value_day AS earlier_day
FROM versions later
JOIN versions earlier ON earlier.document_id = later.previous_id AND earlier.published_at < later.published_at
JOIN rg_fact.fact b ON b.document_id = later.document_id AND b.row_key IS NOT NULL AND replace(b.column_name, ' ', '') = '정정전'
JOIN rg_fact.fact a ON a.document_id = earlier.document_id AND a.row_key IS NULL
                   AND replace(a.item_path, ' ', '') LIKE '%' || replace(b.row_key, ' ', '')
WHERE 1 = (SELECT count(*) FROM rg_fact.fact x WHERE x.document_id = earlier.document_id AND x.row_key IS NULL
           AND replace(x.item_path, ' ', '') LIKE '%' || replace(b.row_key, ' ', ''))
ORDER BY ALL;
