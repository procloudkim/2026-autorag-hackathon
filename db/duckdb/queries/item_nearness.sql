-- How close each name is to the question.
SELECT name, array_cosine_similarity(vector, $question::FLOAT[1024])
FROM rg_fact.item_vector
WHERE name IN (SELECT unnest($names));
