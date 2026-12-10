SELECT relation.relation_id, relation.kind, relation.origin_id, relation.target_id, relation.stance,
       document.document_id, document.published_at, span.span_id, span.page, span.location,
       span.start_offset, span.end_offset, span.normalized_sha256, span.quote, source.url, source.raw_sha256
FROM rg_etl.relation AS relation
JOIN rg_etl.span AS span USING (namespace, snapshot, span_id)
JOIN rg_etl.document AS document USING (namespace, snapshot, document_id)
JOIN rg_etl.source AS source USING (namespace, snapshot, source_id)
WHERE namespace = ? AND snapshot = ?
ORDER BY relation.relation_id
