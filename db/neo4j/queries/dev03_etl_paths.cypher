MATCH (origin:RG_ETL_Record:RG_ETL_Entity {namespace: $namespace, snapshot: $snapshot, record_id: 'entity:' + $subject})
      -[a]->(middle:RG_ETL_Entity)-[b]->(target:RG_ETL_Entity)
WHERE all(edge IN [a,b] WHERE type(edge) STARTS WITH 'RG_ETL_'
    AND edge.namespace = $namespace AND edge.snapshot = $snapshot
    AND edge.published_at <= date($cutoff) AND edge.stance <> 'mitigation'
    AND edge.evidence_id IN $allowed_ids)
  AND any(edge IN [a,b] WHERE edge.evidence_id IN $seed_ids)
  AND origin <> middle AND middle <> target AND origin <> target
  AND (a.stance = 'provenance') = (b.stance = 'provenance')
WITH origin, middle, target, a, b,
    CASE WHEN a.stance = 'provenance' THEN 1 ELSE 0 END AS provenance_rank,
    [i IN range(0, size($seed_ids)-1) WHERE $seed_ids[i] IN [a.evidence_id, b.evidence_id] | i][0] AS seed_rank
ORDER BY provenance_rank, seed_rank, a.evidence_id, b.evidence_id, origin.name, middle.name, target.name
LIMIT $budget
MATCH (first:RG_ETL_Record:RG_ETL_Span {namespace: $namespace, snapshot: $snapshot, record_id: 'span:' + a.evidence_id})
MATCH (second:RG_ETL_Record:RG_ETL_Span {namespace: $namespace, snapshot: $snapshot, record_id: 'span:' + b.evidence_id})
MATCH (source1:RG_ETL_Record:RG_ETL_Source {namespace: $namespace, snapshot: $snapshot, record_id: 'source:' + first.source_id})
MATCH (source2:RG_ETL_Record:RG_ETL_Source {namespace: $namespace, snapshot: $snapshot, record_id: 'source:' + second.source_id})
RETURN [origin.name,middle.name,target.name] AS entities, [a.kind,b.kind] AS relations,
    [first.span_id,second.span_id] AS evidence_ids,
    [{source_url: source1.url, source_sha256: source1.raw_sha256, document_id: first.document_id,
      published_at: toString(a.published_at), page: first.page, location: first.location,
      start_offset: first.start_offset, end_offset: first.end_offset, quote: first.quote},
     {source_url: source2.url, source_sha256: source2.raw_sha256, document_id: second.document_id,
      published_at: toString(b.published_at), page: second.page, location: second.location,
      start_offset: second.start_offset, end_offset: second.end_offset, quote: second.quote}] AS lineage
ORDER BY provenance_rank, seed_rank, evidence_ids, entities
