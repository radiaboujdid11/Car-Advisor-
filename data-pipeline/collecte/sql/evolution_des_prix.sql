-- Changements de prix entre deux collectes (historique SCD type 2) : ancien et nouveau prix.
WITH periodes AS (
    SELECT
        source_id,
        valide_du,
        prix_showroom_dh AS nouveau_prix_dh,
        lag(prix_showroom_dh) OVER (PARTITION BY source_id ORDER BY valide_du) AS ancien_prix_dh
    FROM prix_historique
)
SELECT
    v.marque,
    v.modele,
    v.version,
    p.valide_du AS change_le,
    p.ancien_prix_dh,
    p.nouveau_prix_dh,
    round(100.0 * (p.nouveau_prix_dh - p.ancien_prix_dh) / p.ancien_prix_dh, 1) AS variation_pct
FROM periodes AS p
JOIN dim_version AS v USING (source_id)
WHERE p.ancien_prix_dh IS NOT NULL
ORDER BY change_le DESC, abs(variation_pct) DESC;
