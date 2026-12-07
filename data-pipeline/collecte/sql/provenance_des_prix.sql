-- Provenance des prix affichés sur le site : vérifié (contrôle qualité), annoncé par la presse
-- (prix de lancement) ou seulement indicatif.
SELECT
    CASE
        WHEN prix_verifie_le IS NOT NULL THEN 'vérifié'
        WHEN prix_lancement_le IS NOT NULL THEN 'lancement (presse)'
        ELSE 'indicatif'
    END AS provenance,
    count(*) AS voitures,
    round(100.0 * count(*) / sum(count(*)) OVER (), 1) AS part_pct
FROM catalogue
GROUP BY provenance
ORDER BY voitures DESC;
