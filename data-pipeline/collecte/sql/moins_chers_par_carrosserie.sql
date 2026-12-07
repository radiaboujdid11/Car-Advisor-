-- Les 3 modèles les moins chers de chaque carrosserie (prix d'entrée actuel à la source),
-- parmi les modèles encore commercialisés.
WITH entree AS (
    SELECT v.carrosserie, v.marque, v.modele, min(h.prix_showroom_dh) AS prix_entree_dh
    FROM prix_historique AS h
    JOIN dim_version AS v USING (source_id)
    JOIN dim_modele AS m USING (url_modele)
    WHERE m.commercialise AND h.est_actuel AND v.encore_listee AND h.prix_showroom_dh > 0
    GROUP BY v.carrosserie, v.marque, v.modele
)
SELECT
    carrosserie,
    row_number() OVER (PARTITION BY carrosserie ORDER BY prix_entree_dh) AS rang,
    marque,
    modele,
    prix_entree_dh
FROM entree
QUALIFY rang <= 3
ORDER BY carrosserie, rang;
