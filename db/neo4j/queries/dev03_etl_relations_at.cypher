MATCH (origin:RG_ETL_Entity {namespace: $namespace, snapshot: $snapshot})
      -[edge]->(target:RG_ETL_Entity {namespace: $namespace, snapshot: $snapshot})
WHERE edge.namespace = $namespace AND edge.snapshot = $snapshot
  AND type(edge) STARTS WITH 'RG_ETL_' AND edge.kind = $kind
  AND edge.published_at <= date($cutoff)
MATCH (span:RG_ETL_Span {namespace: $namespace, snapshot: $snapshot, span_id: edge.evidence_id})
MATCH (source:RG_ETL_Source {namespace: $namespace, snapshot: $snapshot, source_id: span.source_id})
RETURN origin.name AS origin, target.name AS target, type(edge) AS relationship_type,
       edge.document_id AS document_id, toString(edge.published_at) AS published_at,
       edge.amount AS amount, edge.currency AS currency, edge.amount_field AS amount_field,
       span.location AS location, span.start_offset AS start_offset, span.end_offset AS end_offset,
       span.quote AS quote, source.raw_sha256 AS source_sha256
ORDER BY document_id, relationship_type
