"""Historique des collectes et entrepôt DuckDB.

Chaque collecte garde une photo datée de ses versions (historique/versions_AAAA-MM-JJ.parquet) ;
l'entrepôt est reconstruit entièrement à partir de ces photos (opération idempotente).
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

SNAPSHOT_PREFIX = "versions_"
SQL_DIR = Path(__file__).resolve().parents[2] / "sql"  # requêtes d'analyse versionnées


def snapshot_path(directory: Path, date: str) -> Path:
    return directory / f"{SNAPSHOT_PREFIX}{date}.parquet"


def save_snapshot(versions: pd.DataFrame, directory: Path, date: str) -> Path:
    """Écrit la photo du jour ; une seconde collecte le même jour remplace la première."""
    directory.mkdir(parents=True, exist_ok=True)
    path = snapshot_path(directory, date)
    versions.to_parquet(path, index=False)
    return path


def snapshots(directory: Path) -> list[Path]:
    return sorted(directory.glob(f"{SNAPSHOT_PREFIX}*.parquet"))


# Modèle en étoile reconstruit à chaque fois à partir des photos (ordre d'exécution).
SCHEMA_SQL = [
    # Couche brute : toutes les photos, avec leur date (tirée du nom du fichier).
    r"""
    CREATE OR REPLACE TABLE versions_brutes AS
    SELECT *, CAST(regexp_extract(filename, 'versions_(\d{4}-\d{2}-\d{2})', 1) AS DATE)
              AS date_photo
    FROM read_parquet(?, union_by_name = true, filename = true)
    """,
    # Faits : le prix de chaque version à chaque collecte.
    """
    CREATE OR REPLACE TABLE fait_prix AS
    SELECT source_id, date_photo, prix_showroom_dh, prix_cle_en_main_dh
    FROM versions_brutes
    """,
    # Dimension version : attributs de la photo la plus récente où elle apparaît.
    """
    CREATE OR REPLACE TABLE dim_version AS
    WITH dernieres AS (
        SELECT *, row_number() OVER (PARTITION BY source_id ORDER BY date_photo DESC) AS rang,
               min(date_photo) OVER (PARTITION BY source_id) AS premiere_vue,
               max(date_photo) OVER (PARTITION BY source_id) AS derniere_vue
        FROM versions_brutes
    )
    SELECT source_id, url_modele, marque, modele, version, annee, energie, transmission,
           carrosserie, places, puissance_ch, consommation_l100km, volume_coffre_l, source_url,
           lastmod_sitemap, premiere_vue, derniere_vue,
           derniere_vue = (SELECT max(date_photo) FROM versions_brutes) AS encore_listee
    FROM dernieres WHERE rang = 1
    """,
    # Dimension modèle : une ligne par page modèle de la source. La source garde les fiches des
    # modèles arrêtés ; un modèle est « commercialisé » si l'une de ses fiches a été mise à jour
    # (lastmod du plan du site) dans les 6 mois précédant la dernière collecte.
    """
    CREATE OR REPLACE TABLE dim_modele AS
    SELECT url_modele, any_value(marque) AS marque, any_value(modele) AS modele,
           count(*) FILTER (WHERE encore_listee) AS versions_listees,
           max(annee) AS annee_la_plus_recente,
           max(CAST(left(lastmod_sitemap, 10) AS DATE)) AS derniere_maj_source,
           coalesce(derniere_maj_source >= (SELECT max(date_photo) FROM versions_brutes)
                    - INTERVAL 180 DAY, false) AS commercialise
    FROM dim_version GROUP BY url_modele
    """,
    # Historique des prix (SCD type 2) : une ligne par période où le prix n'a pas changé.
    """
    CREATE OR REPLACE TABLE prix_historique AS
    WITH avec_precedent AS (
        SELECT *, lag(prix_showroom_dh) OVER (PARTITION BY source_id ORDER BY date_photo)
                  AS prix_precedent,
               row_number() OVER (PARTITION BY source_id ORDER BY date_photo) AS rang
        FROM fait_prix
    ),
    changements AS (
        SELECT source_id, prix_showroom_dh, date_photo AS valide_du
        FROM avec_precedent
        WHERE rang = 1 OR prix_showroom_dh IS DISTINCT FROM prix_precedent
    )
    SELECT source_id, prix_showroom_dh, valide_du,
           lead(valide_du) OVER (PARTITION BY source_id ORDER BY valide_du) AS valide_au,
           valide_au IS NULL AS est_actuel
    FROM changements
    """,
]


def build(
    db_path: Path | str,
    snapshot_dir: Path,
    catalog: list[dict],
    mapping: pd.DataFrame | None,
    eur_to_mad: float,
) -> dict[str, int]:
    """Reconstruit l'entrepôt ; renvoie le nombre de lignes de chaque table."""
    import duckdb

    files = snapshots(snapshot_dir)
    if not files:
        raise FileNotFoundError(f"aucune photo dans {snapshot_dir} : lancez d'abord « collecte »")
    catalogue = pd.DataFrame(
        [
            {
                "car_id": c["id"],
                "carquery_id": c["carquery_id"],
                "marque": c["make"],
                "modele": c["model"],
                "annee": c["year"],
                "categorie": c["category"],
                "prix_dh": round(c["price_eur"] * eur_to_mad),
                "puissance_ch": c["power_hp"],
                "prix_source": c.get("price_source"),
                "prix_verifie_le": c.get("price_verified_at"),
                "prix_lancement_le": c.get("price_launch_at"),
            }
            for c in catalog
        ]
    )
    correspondance = (
        mapping.rename(columns={"url_moteur": "url_modele"})[
            ["marque", "modele", "url_modele", "statut"]
        ]
        if mapping is not None
        else pd.DataFrame(columns=["marque", "modele", "url_modele", "statut"])
    )
    with duckdb.connect(str(db_path)) as con:
        con.execute(SCHEMA_SQL[0], [[str(f) for f in files]])
        for sql in SCHEMA_SQL[1:]:
            con.execute(sql)
        con.register("catalogue_df", catalogue)
        con.register("correspondance_df", correspondance)
        con.execute("CREATE OR REPLACE TABLE catalogue AS SELECT * FROM catalogue_df")
        con.execute("CREATE OR REPLACE TABLE correspondance AS SELECT * FROM correspondance_df")
        tables = [
            "versions_brutes", "fait_prix", "dim_version", "dim_modele",
            "prix_historique", "catalogue", "correspondance",
        ]  # fmt: skip
        return {t: con.execute(f"SELECT count(*) FROM {t}").fetchone()[0] for t in tables}


def queries() -> list[str]:
    """Noms des requêtes d'analyse disponibles (fichiers sql/*.sql)."""
    return sorted(p.stem for p in SQL_DIR.glob("*.sql"))


def run_query(db_path: Path | str, name: str) -> pd.DataFrame:
    """Exécute une requête de sql/ sur l'entrepôt (lecture seule)."""
    import duckdb

    path = SQL_DIR / f"{name}.sql"
    if not path.exists():
        raise KeyError(f"requête inconnue « {name} » ; disponibles : {', '.join(queries())}")
    with duckdb.connect(str(db_path), read_only=True) as con:
        return con.execute(path.read_text(encoding="utf-8")).df()
