-- 유효한 공시: public on the day and not replaced by a later version of its family that was public by then.
-- Every query that needs "what stood on a day" goes through this one definition.
CREATE OR REPLACE MACRO rg_fact.standing_documents(as_of) AS TABLE
SELECT d.*
FROM rg_fact.document d
WHERE d.published_at <= CAST(as_of AS DATE)
  AND d.family_id IS NOT NULL
  AND NOT EXISTS (
      SELECT 1 FROM rg_fact.document later
      WHERE later.family_id = d.family_id AND later.published_at <= CAST(as_of AS DATE)
        AND (later.published_at, later.document_id) > (d.published_at, d.document_id));

-- 행동 사례 as they could be known on a day: one row per standing filing and behaviour.
-- decided_on is the day the first version was filed, so a later correction does not move the decision in time.
-- A case records that the behaviour happened and how large it was; it is not a verdict on the company.
-- 주의 사건 (embezzlement, unfaithful disclosure and the like) are outcomes and are kept out of this list.
CREATE OR REPLACE MACRO rg_fact.behavior_cases(as_of) AS TABLE
WITH standing AS (
    SELECT * FROM rg_fact.standing_documents(as_of)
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
           max(round((before.value_number - after.value_number) / before.value_number * 100, 2))
    FROM standing d
    JOIN rg_fact.fact before ON before.document_id = d.document_id AND replace(before.column_name, ' ', '') LIKE '조정전전환가액%'
    JOIN rg_fact.fact after ON after.document_id = d.document_id AND after.table_no = before.table_no
                           AND after.row_no = before.row_no AND replace(after.column_name, ' ', '') LIKE '조정후전환가액%'
    WHERE d.base_form LIKE '전환가액%조정%' AND after.value_number < before.value_number AND before.value_number > 0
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
           CASE WHEN d.base_form LIKE '%해제%' OR d.base_form LIKE '%취소%' THEN NULL
                WHEN d.base_form LIKE '소송등의제기%경영권분쟁%' THEN 'control_dispute'
                WHEN d.base_form LIKE '최대주주변경%' AND d.base_form NOT LIKE '%담보제공%' THEN 'controlling_shareholder_change'
                WHEN d.base_form LIKE '%영업정지%' THEN 'business_suspension'
                WHEN d.base_form LIKE '거래처와의거래중단%' THEN 'customer_loss'
                WHEN d.base_form LIKE '채무인수결정%' THEN 'debt_assumption'
                WHEN d.base_form LIKE '타인에대한담보제공결정%' THEN 'collateral_for_others'
                WHEN d.base_form LIKE '%감자결정%' THEN 'capital_reduction'
           END, NULL, NULL
    FROM standing d
)
SELECT m.document_id, d.company, d.first_day AS decided_on, d.published_at, m.behavior, m.measure,
       CAST(m.value AS DOUBLE) AS value, d.form, d.source_url, d.corp_code
FROM measured m JOIN rg_fact.document d USING (document_id)
WHERE m.behavior IS NOT NULL
UNION ALL
-- Every correction filed by the day is a record of its own, dated by its own filing.
SELECT d.document_id, d.company, d.published_at, d.published_at, 'correction', NULL, NULL, d.form, d.source_url, d.corp_code
FROM rg_fact.document d
WHERE d.published_at <= CAST(as_of AS DATE) AND (d.corrects_day IS NOT NULL OR d.form LIKE '[%정정%');
