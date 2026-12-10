UNWIND $edges AS row
MATCH (origin:RG_ETL_Entity {namespace: $namespace, snapshot: $snapshot, entity_id: row.origin_id})
MATCH (target:RG_ETL_Entity {namespace: $namespace, snapshot: $snapshot, entity_id: row.target_id})
MERGE (origin)-[edge:$(row.relationship_type) {namespace: $namespace, snapshot: $snapshot, relation_id: row.relation_id}]->(target)
SET edge.kind = row.kind, edge.evidence_id = row.span_id, edge.published_at = date(row.published_at),
    edge.stance = row.stance, edge.document_id = row.document_id, edge.decision_event_id = row.decision_event_id,
    edge.amount = row.amount, edge.currency = row.currency, edge.amount_field = row.amount_field
RETURN count(edge) AS count
