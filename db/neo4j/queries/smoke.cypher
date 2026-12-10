CALL dbms.components() YIELD name, versions, edition
WHERE name = $component
RETURN name AS engine, versions[0] AS version, edition, $probe + 1 AS result
