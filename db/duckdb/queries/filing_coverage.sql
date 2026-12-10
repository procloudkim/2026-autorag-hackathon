WITH edges AS (
    SELECT s.document_id, COUNT(DISTINCT r.relation_id) FILTER (
        WHERE r.kind NOT IN ('FILED_DISCLOSURE', 'HAS_SOURCE_SECTION')
    ) AS semantic_edges,
    COUNT(DISTINCT r.relation_id) FILTER (
        WHERE r.kind IN ('FILED_DISCLOSURE', 'HAS_SOURCE_SECTION')
    ) AS provenance_edges,
    list_sort(list(DISTINCT r.kind) FILTER (
        WHERE r.kind NOT IN ('FILED_DISCLOSURE', 'HAS_SOURCE_SECTION')
    )) AS semantic_types
    FROM rg_etl.span s JOIN rg_etl.relation r USING (namespace, snapshot, span_id)
    WHERE s.namespace = ? AND s.snapshot = ?
    GROUP BY s.document_id
)
SELECT d.document_id, CAST(d.published_at AS VARCHAR) AS published_at, d.title,
       json_extract_string(e.details, '$.filing_company') AS filing_company,
       json_extract_string(e.details, '$.dart_corp_code') AS dart_corp_code,
       json_extract_string(e.details, '$.index_company_label') AS index_company_label,
       edges.semantic_edges, edges.provenance_edges, edges.semantic_types
FROM rg_etl.document d
LEFT JOIN rg_etl.event e ON d.namespace = e.namespace AND d.snapshot = e.snapshot
    AND d.document_id = e.document_id AND e.event_type = 'DISCLOSURE_INDEX_ENTRY'
LEFT JOIN edges ON edges.document_id = d.document_id
WHERE d.namespace = ? AND d.snapshot = ?
ORDER BY d.document_id
