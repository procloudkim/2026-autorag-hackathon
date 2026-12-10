SELECT (SELECT count(*) FROM document) AS document_count,
       (SELECT count(*) FROM source) AS capture_count
