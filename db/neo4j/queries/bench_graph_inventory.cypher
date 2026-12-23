MATCH (origin:RG_ETL_Entity)-[edge]->(target:RG_ETL_Entity)
WHERE type(edge) = 'RG_ETL_' + edge.kind
  AND all(record IN [origin, edge, target]
          WHERE record.namespace = $namespace AND record.snapshot = $snapshot)
RETURN edge.relation_id AS relation_id, edge.kind AS kind, origin.entity_id AS origin_id,
       target.entity_id AS target_id, edge.stance AS stance, edge.document_id AS document_id,
       toString(edge.published_at) AS published_at, edge.evidence_id AS span_id
ORDER BY relation_id
