-- Part des versions électrifiées (hybride, hybride rechargeable, électrique) parmi les versions
-- encore listées des modèles commercialisés, par marque.
SELECT
    marque,
    count(*) AS versions,
    count(*) FILTER (WHERE energie IN ('hybride', 'hybride_rechargeable', 'electrique'))
        AS electrifiees,
    round(100.0 * electrifiees / versions, 1) AS part_electrifiee_pct
FROM dim_version
JOIN dim_modele USING (url_modele, marque)
WHERE encore_listee AND commercialise
GROUP BY marque
HAVING count(*) >= 5
ORDER BY part_electrifiee_pct DESC, marque;
