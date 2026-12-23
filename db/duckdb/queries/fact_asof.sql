-- Compare only with the preceding loaded member of this family, never an unrelated same-day filing.
, target AS (
    SELECT d.*, (SELECT max_by(p.document_id, (p.published_at, p.document_id))
                 FROM rg_fact.document p WHERE p.family_id = d.family_id
                 AND (p.published_at, p.document_id) < (d.published_at, d.document_id)) AS previous_id
    FROM standing d WHERE $form IS NULL OR d.base_form = $form
), cells AS (
    SELECT f.document_id, list(struct_insert(f, published_at := d.published_at, source_url := d.source_url)
                               ORDER BY f.table_no, f.row_no, f.column_name) AS entries
    FROM rg_fact.fact f
    JOIN rg_fact.document d USING (document_id)
    WHERE f.document_id IN (SELECT document_id FROM target UNION ALL SELECT previous_id FROM target)
    GROUP BY f.document_id
)
SELECT d.document_id, d.company, d.corp_code, d.reporter, d.form, d.base_form, d.published_at, d.source_url,
       list_filter(c.entries, lambda f: f.item_path = $item
                   AND ($row_key IS NULL OR f.row_key = $row_key)
                   AND ($column IS NULL OR f.column_name = $column)) AS requested,
       coalesce(c.entries, []) AS current_cells, coalesce(p.entries, []) AS previous_cells
FROM target d
LEFT JOIN cells c USING (document_id)
LEFT JOIN cells p ON p.document_id = d.previous_id
ORDER BY d.published_at DESC, d.document_id DESC;
