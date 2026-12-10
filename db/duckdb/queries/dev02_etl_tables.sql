WITH active AS (SELECT ? AS namespace, ? AS snapshot)
SELECT (SELECT count(*) FROM rg_etl.document JOIN active USING (namespace, snapshot)) AS document_count,
       (SELECT count(*) FROM rg_etl.source JOIN active USING (namespace, snapshot)) AS capture_count
