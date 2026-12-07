-- Écart entre le prix du catalogue et le prix d'entrée relevé à la source, par marque.
-- Prix d'entrée : version la moins chère de l'année modèle la plus récente encore listée
-- (même règle que le rapport de collecte). Modèles du catalogue : millésime le plus récent.
WITH listees AS (
    SELECT v.url_modele, v.annee, h.prix_showroom_dh
    FROM prix_historique AS h
    JOIN dim_version AS v USING (source_id)
    WHERE h.est_actuel AND v.encore_listee AND h.prix_showroom_dh > 0
),
entree AS (
    SELECT url_modele, min(prix_showroom_dh) AS prix_entree_dh
    FROM listees
    WHERE (url_modele, annee) IN (SELECT url_modele, max(annee) FROM listees GROUP BY url_modele)
    GROUP BY url_modele
),
catalogue_recent AS (
    SELECT marque, modele, arg_max(prix_dh, annee) AS prix_dh
    FROM catalogue
    GROUP BY marque, modele
),
ecarts AS (
    SELECT c.marque, 100.0 * (c.prix_dh - e.prix_entree_dh) / e.prix_entree_dh AS ecart_pct
    FROM catalogue_recent AS c
    JOIN correspondance AS k
        ON k.marque = c.marque AND k.modele = c.modele AND k.statut IN ('auto', 'valide')
    JOIN entree AS e ON e.url_modele = k.url_modele
)
SELECT
    marque,
    count(*) AS modeles_compares,
    round(median(ecart_pct), 1) AS ecart_median_pct,
    round(max(abs(ecart_pct)), 1) AS ecart_max_abs_pct,
    count(*) FILTER (WHERE abs(ecart_pct) <= 5) AS dans_la_fourchette
FROM ecarts
GROUP BY marque
HAVING count(*) >= 2
ORDER BY abs(ecart_median_pct) DESC, marque;
