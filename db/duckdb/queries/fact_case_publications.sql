-- The original can be published after the submission date stated in the correction.
SELECT c.*,
       (SELECT list(d.document_id ORDER BY d.document_id)
        FROM rg_fact.document d
        WHERE d.family_id = standing.family_id AND d.published_at <= c.published_at
          AND d.document_id <> c.document_id AND d.corrects_day IS NULL
          AND NOT regexp_matches(d.form, '\[[^]]*(정정|첨부)[^]]*\]')) AS original_ids
FROM rg_fact.behavior_cases($day) c
JOIN rg_fact.document standing USING (document_id)
WHERE c.behavior <> 'correction'
ORDER BY c.published_at, c.document_id, c.behavior;
