UNWIND $rows AS row
MERGE (source:DEV03Entity {entity_id: row.origin_id})
SET source.name = row.origin_name
MERGE (target:DEV03Entity {entity_id: row.target_id})
SET target.name = row.target_name
MERGE (source)-[edge:DEV03_RELATION {evidence_id: row.evidence_id}]->(target)
SET edge.kind = row.kind,
    edge.document_id = row.document_id,
    edge.published_at = date(row.published_at),
    edge.source_url = row.source_url,
    edge.location = row.location,
    edge.stance = row.stance
RETURN count(edge) AS loaded
