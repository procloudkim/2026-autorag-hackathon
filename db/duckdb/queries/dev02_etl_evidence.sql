SELECT span.span_id, document.document_id, document.title,
       CAST(document.published_at AS VARCHAR), source.url,
       span.location, span.quote, source.raw_sha256,
       span.start_offset, span.end_offset, span.page, span.normalized_sha256,
       source.filename, relation.origin_id, origin.name,
       relation.target_id, target.name, relation.kind, relation.stance
FROM relation
JOIN span ON span.span_id = relation.span_id
JOIN document ON document.document_id = span.document_id
JOIN source ON source.source_id = span.source_id
JOIN entity AS origin ON origin.entity_id = relation.origin_id
JOIN entity AS target ON target.entity_id = relation.target_id
ORDER BY span.span_id, relation.relation_id
