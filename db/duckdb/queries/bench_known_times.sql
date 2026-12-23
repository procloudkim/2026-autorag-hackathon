SELECT relation_id, valid_from, valid_to, replaced_at
FROM relation_times
WHERE known_on <= ? AND evidence_id IN (SELECT unnest(?::VARCHAR[]))
ORDER BY relation_id, known_on;
