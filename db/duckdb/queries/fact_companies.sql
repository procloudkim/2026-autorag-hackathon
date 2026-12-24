-- One row per company with stored filings: its latest name, every name on its filings and the days these cover.
WITH codes AS (  -- some filings were stored without the code of the company
    SELECT company, max(corp_code) AS corp_code FROM rg_fact.document GROUP BY company
)
SELECT max_by(d.company, (d.published_at, d.document_id)) AS company, list(DISTINCT d.company ORDER BY d.company) AS names,
       count(*) AS documents, min(d.published_at) AS first_day, max(d.published_at) AS last_day
FROM rg_fact.document d
JOIN codes c USING (company)
WHERE d.family_id IS NOT NULL
GROUP BY coalesce(c.corp_code, d.company)
ORDER BY company;
