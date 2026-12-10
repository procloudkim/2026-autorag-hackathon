MATCH (subject:DEV03Entity {entity_id: $subject})-[first:DEV03_RELATION]->(middle)
      -[second:DEV03_RELATION]->(target)
WHERE subject <> target
  AND first.published_at <= date($cutoff)
  AND second.published_at <= date($cutoff)
  AND first.stance <> 'mitigation' AND second.stance <> 'mitigation'
  AND first.evidence_id IN $allowed_ids AND second.evidence_id IN $allowed_ids
  AND (first.evidence_id IN $seed_ids OR second.evidence_id IN $seed_ids)
RETURN [subject.name, middle.name, target.name] AS entities,
       [first.kind, second.kind] AS relations,
       [first.evidence_id, second.evidence_id] AS evidence_ids
ORDER BY evidence_ids, entities
LIMIT $budget
