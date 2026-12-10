SELECT item.evidence_id, sum(CASE WHEN contains(item.content, term.value) THEN 1 ELSE 0 END) AS score
FROM unnest(?::STRUCT(evidence_id VARCHAR, content VARCHAR)[]) AS input(item)
CROSS JOIN unnest(?::VARCHAR[]) AS term(value)
GROUP BY item.evidence_id
HAVING score > 0
ORDER BY score DESC, item.evidence_id
LIMIT ?
