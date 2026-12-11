-- Every loaded filing with the behaviours the body rules found for its family, to set beside what its title says.
SELECT d.document_id, d.form,
       (SELECT string_agg(DISTINCT c.behavior, ',') FROM rg_fact.behavior_case c
        JOIN rg_fact.document standing ON standing.document_id = c.document_id
        WHERE standing.family_id = d.family_id AND c.behavior <> 'correction') AS behaviours
FROM rg_fact.document d
ORDER BY d.document_id;
