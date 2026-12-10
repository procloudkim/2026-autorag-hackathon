SELECT span.span_id, document.document_id, document.title,
       CAST(document.published_at AS VARCHAR), source.url,
       span.location, span.quote, source.raw_sha256,
       span.start_offset, span.end_offset, span.page, span.normalized_sha256,
       source.source_id, relation.origin_id, origin.name,
       relation.target_id, target.name, relation.kind, relation.stance
FROM rg_etl.relation
JOIN rg_etl.span USING (namespace, snapshot, span_id)
JOIN rg_etl.document USING (namespace, snapshot, document_id)
JOIN rg_etl.source USING (namespace, snapshot, source_id)
JOIN rg_etl.entity AS origin ON origin.namespace = relation.namespace
    AND origin.snapshot = relation.snapshot AND origin.entity_id = relation.origin_id
JOIN rg_etl.entity AS target ON target.namespace = relation.namespace
    AND target.snapshot = relation.snapshot AND target.entity_id = relation.target_id
WHERE relation.namespace = ? AND relation.snapshot = ?
ORDER BY span.span_id, relation.relation_id
