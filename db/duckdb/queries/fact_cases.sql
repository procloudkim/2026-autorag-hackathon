-- Behaviours that can work against shareholders, one row per filing and behaviour, read from the version that stands.
-- A case records that the behaviour happened and how large it was; it is not a verdict on the company.
INSERT INTO rg_fact.behavior_case
WITH standing AS (
    SELECT d.* FROM rg_fact.document d
    WHERE NOT EXISTS (
        SELECT 1 FROM rg_fact.document c
        WHERE c.company = d.company AND c.base_form = d.base_form
          AND c.corrects_day = coalesce(d.corrects_day, d.published_at)
          AND (c.published_at, c.document_id) > (d.published_at, d.document_id))
), measured AS (
    SELECT d.document_id, 'debt_guarantee' AS behavior, '자기자본대비(%)' AS measure, max(f.value_number) AS value
    FROM standing d JOIN rg_fact.fact f USING (document_id)
    WHERE d.base_form LIKE '타인에대한채무보증결정%' AND replace(f.item_path, ' ', '') LIKE '%채무보증내역>자기자본대비(\%)' ESCAPE '\'
    GROUP BY d.document_id
    UNION ALL
    SELECT d.document_id, 'lending', '자기자본대비(%)', max(f.value_number)
    FROM standing d JOIN rg_fact.fact f USING (document_id)
    WHERE d.base_form LIKE '금전대여결정%' AND replace(f.item_path, ' ', '') LIKE '%자기자본대비(\%)' ESCAPE '\'
    GROUP BY d.document_id
    UNION ALL
    SELECT d.document_id, 'refixing_down', '전환가액 하락률(%)',
           max(round((b.value_number - a.value_number) / b.value_number * 100, 2))
    FROM standing d
    JOIN rg_fact.fact b ON b.document_id = d.document_id AND replace(b.column_name, ' ', '') LIKE '조정전전환가액%'
    JOIN rg_fact.fact a ON a.document_id = d.document_id AND a.table_no = b.table_no AND a.row_no = b.row_no
                       AND replace(a.column_name, ' ', '') LIKE '조정후전환가액%'
    WHERE d.base_form LIKE '전환가액%조정%' AND a.value_number < b.value_number AND b.value_number > 0
    GROUP BY d.document_id
    UNION ALL
    SELECT d.document_id, 'convertible_bond_issue', '권면총액(원)', max(f.value_number)
    FROM standing d JOIN rg_fact.fact f USING (document_id)
    WHERE d.base_form LIKE '%전환사채권발행결정%' AND replace(f.item_path, ' ', '') LIKE '2.사채의권면%총액(원)'
    GROUP BY d.document_id
    UNION ALL
    SELECT d.document_id, 'third_party_allotment', NULL, NULL
    FROM standing d JOIN rg_fact.fact f USING (document_id)
    WHERE d.base_form LIKE '%유상증자결정%' AND replace(f.item_path, ' ', '') = '5.증자방식' AND f.value_text LIKE '제3자배정%'
    GROUP BY d.document_id
    UNION ALL
    SELECT d.document_id, 'controlling_stake_pledged', '누적 담보제공 계약 건수(건)', max(f.value_number)
    FROM standing d JOIN rg_fact.fact f USING (document_id)
    WHERE d.base_form LIKE '최대주주변경을수반하는주식담보제공계약체결%' AND f.item_path LIKE '%누적 담보제공 계약 건수%'
    GROUP BY d.document_id
    UNION ALL
    SELECT d.document_id,
           CASE WHEN d.base_form LIKE '불성실공시법인지정%' THEN 'unfaithful_disclosure'
                WHEN d.base_form LIKE '%횡령%' OR d.base_form LIKE '%배임%' THEN 'embezzlement'
                WHEN d.base_form LIKE '소송등의제기%경영권분쟁%' THEN 'control_dispute'
                WHEN d.base_form LIKE '최대주주변경%' AND d.base_form NOT LIKE '%담보제공%' THEN 'controlling_shareholder_change'
                WHEN d.base_form LIKE '%영업정지%' THEN 'business_suspension'
                WHEN d.base_form LIKE '거래처와의거래중단%' THEN 'customer_loss'
                WHEN d.base_form LIKE '채무인수결정%' THEN 'debt_assumption'
                WHEN d.base_form LIKE '타인에대한담보제공결정%' THEN 'collateral_for_others'
                WHEN d.base_form LIKE '%감자결정%' THEN 'capital_reduction'
           END, NULL, NULL
    FROM standing d
    UNION ALL
    SELECT d.document_id, 'correction', NULL, NULL FROM rg_fact.document d WHERE d.corrects_day IS NOT NULL OR d.form LIKE '[%정정%'
)
SELECT m.document_id, d.company, d.published_at, m.behavior, m.measure, CAST(m.value AS DOUBLE), d.form, d.source_url
FROM measured m JOIN rg_fact.document d USING (document_id)
WHERE m.behavior IS NOT NULL;
