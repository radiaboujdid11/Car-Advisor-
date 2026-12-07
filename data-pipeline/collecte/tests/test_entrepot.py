from __future__ import annotations

import duckdb
import pandas as pd
import pytest

from moteur_scraper.entrepot import build, queries, run_query, save_snapshot


def version(source_id, prix, **extra):
    return {
        "source_id": source_id,
        "source_url": f"https://x.test/fiche-{source_id}.html",
        "url_modele": "https://x.test/marque/modele/",
        "marque": "Marque",
        "modele": "Modèle",
        "version": f"Version {source_id}",
        "annee": 2026,
        "energie": "essence",
        "transmission": "manuelle",
        "carrosserie": "SUV",
        "places": 5.0,
        "prix_showroom_dh": prix,
        "prix_cle_en_main_dh": prix + 5000 if prix else None,
        "puissance_ch": 100,
        "consommation_l100km": 5.0,
        "volume_coffre_l": 400.0,
        "date_collecte": "2026-01-01",
        "lastmod_sitemap": "2026-01-01T00:00:00+00:00",
        **extra,
    }


def test_save_snapshot_une_photo_par_jour(tmp_path):
    first = save_snapshot(pd.DataFrame([version(1, 100_000)]), tmp_path, "2026-01-01")
    again = save_snapshot(pd.DataFrame([version(1, 120_000)]), tmp_path, "2026-01-01")
    assert first == again == tmp_path / "versions_2026-01-01.parquet"
    assert pd.read_parquet(again)["prix_showroom_dh"].tolist() == [120_000]


CATALOG = [
    {
        "id": 7,
        "carquery_id": "ma_marque_modele",
        "make": "Marque",
        "model": "Modèle",
        "year": 2025,
        "category": "eco",
        "price_eur": 10_000,
        "power_hp": 100,
        "price_source": None,
        "price_verified_at": None,
        "price_launch_at": None,
    }
]
MAPPING = pd.DataFrame(
    [{"marque": "Marque", "modele": "Modèle", "url_moteur": "https://x.test/marque/modele/",
      "statut": "auto", "score": 1.0, "commentaire": ""}]
)  # fmt: skip


def two_collections(tmp_path):
    """Version 1 : prix modifié ; version 2 : inchangée ; version 3 : retirée."""
    history = tmp_path / "historique"
    save_snapshot(
        pd.DataFrame([version(1, 100_000), version(2, 200_000), version(3, 300_000)]),
        history,
        "2026-01-01",
    )
    save_snapshot(pd.DataFrame([version(1, 110_000), version(2, 200_000)]), history, "2026-02-01")
    db = tmp_path / "entrepot.duckdb"
    counts = build(db, history, CATALOG, MAPPING, eur_to_mad=10.8)
    return db, counts


def test_build_compte_les_lignes_de_chaque_table(tmp_path):
    _, counts = two_collections(tmp_path)
    assert counts["versions_brutes"] == 5
    assert counts["fait_prix"] == 5
    assert counts["dim_version"] == 3
    assert counts["dim_modele"] == 1
    assert counts["catalogue"] == 1
    assert counts["correspondance"] == 1


def test_historique_des_prix_scd2(tmp_path):
    db, counts = two_collections(tmp_path)
    assert counts["prix_historique"] == 4  # 2 périodes pour la version 1, 1 pour les autres
    with duckdb.connect(str(db), read_only=True) as con:
        rows = con.execute(
            "SELECT prix_showroom_dh, CAST(valide_du AS VARCHAR), CAST(valide_au AS VARCHAR),"
            " est_actuel FROM prix_historique WHERE source_id = 1 ORDER BY valide_du"
        ).fetchall()
        assert rows == [
            (100_000, "2026-01-01", "2026-02-01", False),
            (110_000, "2026-02-01", None, True),
        ]
        listed = dict(con.execute("SELECT source_id, encore_listee FROM dim_version").fetchall())
        assert listed == {1: True, 2: True, 3: False}
        price = con.execute("SELECT prix_dh FROM catalogue").fetchone()[0]
        assert price == 108_000


def test_build_est_idempotent(tmp_path):
    db, first = two_collections(tmp_path)
    second = build(db, tmp_path / "historique", CATALOG, MAPPING, eur_to_mad=10.8)
    assert first == second


@pytest.mark.parametrize("name", queries())
def test_chaque_requete_sql_s_execute(tmp_path, name):
    db, _ = two_collections(tmp_path)
    run_query(db, name)  # pas d'erreur de syntaxe ni de colonne inconnue


def test_requete_evolution_des_prix(tmp_path):
    db, _ = two_collections(tmp_path)
    changes = run_query(db, "evolution_des_prix")
    assert changes[["ancien_prix_dh", "nouveau_prix_dh", "variation_pct"]].values.tolist() == [
        [100_000, 110_000, 10.0]
    ]


def test_requete_ecart_par_marque_et_requete_inconnue(tmp_path):
    db, _ = two_collections(tmp_path)
    # Une seule voiture au catalogue : la marque n'atteint pas le minimum de 2 modèles.
    assert run_query(db, "ecart_par_marque").empty
    with pytest.raises(KeyError):
        run_query(db, "n_existe_pas")


def test_modele_commercialise_selon_la_mise_a_jour_de_la_source(tmp_path):
    history = tmp_path / "historique"
    stale = {"url_modele": "https://x.test/marque/ancien/", "lastmod_sitemap": "2025-01-01"}
    save_snapshot(
        pd.DataFrame([version(1, 100_000), version(2, 90_000, **stale)]), history, "2026-01-01"
    )
    db = tmp_path / "entrepot.duckdb"
    build(db, history, CATALOG, MAPPING, eur_to_mad=10.8)
    with duckdb.connect(str(db), read_only=True) as con:
        flags = dict(con.execute("SELECT url_modele, commercialise FROM dim_modele").fetchall())
    assert flags == {"https://x.test/marque/modele/": True, stale["url_modele"]: False}
    cheapest = run_query(db, "moins_chers_par_carrosserie")
    assert cheapest["prix_entree_dh"].tolist() == [100_000]  # le modèle arrêté est exclu
