WITH selection AS (SELECT ? AS ns, ? AS snap)
SELECT
    (SELECT count(*) FROM rg_etl.source WHERE namespace=ns AND snapshot=snap) AS "source",
    (SELECT count(*) FROM rg_etl.document WHERE namespace=ns AND snapshot=snap) AS "document",
    (SELECT count(*) FROM rg_etl.span WHERE namespace=ns AND snapshot=snap) AS "span",
    (SELECT count(*) FROM rg_etl.entity WHERE namespace=ns AND snapshot=snap) AS "entity",
    (SELECT count(*) FROM rg_etl.event WHERE namespace=ns AND snapshot=snap) AS "event",
    (SELECT count(*) FROM rg_etl.relation WHERE namespace=ns AND snapshot=snap) AS "relation"
FROM selection
