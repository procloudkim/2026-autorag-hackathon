MATCH (origin:RG_ETL_Entity {namespace: $namespace, snapshot: $snapshot, name: $company})
      -[a]->(middle:RG_ETL_Entity)-[b]->(target:RG_ETL_Entity)
WHERE all(record IN [middle, target, a, b]
          WHERE record.namespace = $namespace AND record.snapshot = $snapshot)
  AND all(edge IN [a, b] WHERE type(edge) = 'RG_ETL_' + edge.kind AND edge.stance = 'risk'
          AND edge.published_at <= date($cutoff) AND edge.evidence_id IN $allowed_ids)
  AND any(edge IN [a, b] WHERE edge.evidence_id IN $seed_ids)
  AND origin <> middle AND middle <> target AND origin <> target
RETURN [origin.name, middle.name, target.name] AS entities, [a.kind, b.kind] AS relations,
       [a.relation_id, b.relation_id] AS relation_ids, [a.evidence_id, b.evidence_id] AS evidence_ids,
       COLLECT {
         UNWIND [0, 1] AS i
         WITH i, [a, b][i] AS edge
         MATCH (span:RG_ETL_Span {namespace: $namespace, snapshot: $snapshot, record_id: 'span:' + edge.evidence_id})
         MATCH (source:RG_ETL_Source {namespace: $namespace, snapshot: $snapshot, record_id: 'source:' + span.source_id})
         RETURN {source_url: source.url, source_sha256: source.raw_sha256, document_id: span.document_id,
                 published_at: toString(edge.published_at), page: span.page, location: span.location,
                 start_offset: span.start_offset, end_offset: span.end_offset, quote: span.quote} AS citation
         ORDER BY i
       } AS lineage
ORDER BY relation_ids
