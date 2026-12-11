-- The items one company had standing on the given day: what a question may be connected to.
SELECT DISTINCT d.base_form, f.item_path, f.row_key, f.column_name
FROM rg_fact.standing_documents($day) d
JOIN rg_fact.fact f USING (document_id)
WHERE d.company = $company
ORDER BY ALL;
