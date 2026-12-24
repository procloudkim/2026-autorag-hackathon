-- Shared by the catalog and the item lookup. Related parties are not the reporter.
WITH names AS (  -- a company keeps its code when its name changes; a filing stored without the code goes by its name
    SELECT DISTINCT other.company
    FROM rg_fact.document one
    JOIN rg_fact.document other USING (corp_code)
    WHERE one.company = $company
), filings AS (
    SELECT * FROM rg_fact.standing_documents($day) WHERE company = $company OR company IN (SELECT company FROM names)
), reporters AS (
    SELECT n.document_id, CASE WHEN count(DISTINCT trim(n.value_text)) = 1 THEN min(trim(n.value_text)) END AS reporter
    FROM filings d
    JOIN rg_fact.fact n USING (document_id)
    JOIN rg_fact.fact r USING (document_id, table_no, row_no, row_key, item_path)
    WHERE replace(n.column_name, ' ', '') = '성명(명칭)' AND trim(n.value_text) NOT IN ('', '-')
      AND replace(r.column_name, ' ', '') = '보고자와의관계' AND replace(r.value_text, ' ', '') = '본인'
    GROUP BY n.document_id
), standing AS (
    SELECT d.*, r.reporter FROM filings d LEFT JOIN reporters r USING (document_id)
)
