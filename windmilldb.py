import io
import zipfile
import sqlite_utils
import requests
import shapefile
import numpy as np
from pyproj import Transformer

WINDMILL_ZIP_URL = (
    "https://www.data.gouv.fr/api/1/datasets/r/d26d21cb-5c39-42bd-8bd9-d1c4d84438f9"
)
METAR_DB_FILE = "metar.db"
DB_FILE = "windmill.db"
REQUEST_TIMEOUT = 60

# Lambert 93 (EPSG:2154) → WGS84 (EPSG:4326)
TO_WGS84 = Transformer.from_crs("EPSG:2154", "EPSG:4326", always_xy=True)

FIELDS_TO_KEEP = {
    # Identity (51%)
    "nom_parc", "numero", "id_mat",
    # Technical (50–67%)
    "ht_max", "ht_mat", "ht_nacelle", "diam_rotor", "PU_NOMINAL",
    # Status (75%)
    "en_service", "etat_mat",
    # Location — partial coverage but best available
    "DEPT",       # 29% — department number
    "INSEE_COM",  # 14% — municipality INSEE code
    "NOM_COM",    # 4%  — municipality name
    # Dates (20–26%)
    "date_prod", "DATE_REAL",
}

EARTH_RADIUS_KM = 6371.0


def load_airport_coords(metar_db_path: str) -> tuple[np.ndarray, list[str]]:
    """Load airport ICAO codes and WGS84 coordinates from metar.db."""
    db = sqlite_utils.Database(metar_db_path)
    if "airports" not in db.table_names():
        raise RuntimeError(
            f"No 'airports' table found in {metar_db_path}. "
            "Run metardb.py first to populate it."
        )
    rows = db.execute(
        "SELECT icao, latitude, longitude FROM airports "
        "WHERE latitude IS NOT NULL AND latitude != '' "
        "AND longitude IS NOT NULL AND longitude != ''"
    ).fetchall()
    icaos = [r[0] for r in rows]
    coords = np.radians(np.array([(float(r[1]), float(r[2])) for r in rows]))
    return coords, icaos


def nearest_airport(
    lat: float,
    lon: float,
    airport_coords_rad: np.ndarray,
    airport_icaos: list[str],
) -> tuple[str, float]:
    """Return (icao, distance_km) for the nearest airport using haversine."""
    lat_r, lon_r = np.radians(lat), np.radians(lon)
    dlat = airport_coords_rad[:, 0] - lat_r
    dlon = airport_coords_rad[:, 1] - lon_r
    a = (
        np.sin(dlat / 2) ** 2
        + np.cos(lat_r) * np.cos(airport_coords_rad[:, 0]) * np.sin(dlon / 2) ** 2
    )
    distances = 2 * EARTH_RADIUS_KM * np.arcsin(np.sqrt(a))
    idx = int(np.argmin(distances))
    return airport_icaos[idx], round(float(distances[idx]), 2)


def download_zip(url: str) -> zipfile.ZipFile:
    print("Downloading windmill dataset...")
    response = requests.get(url, timeout=REQUEST_TIMEOUT)
    response.raise_for_status()
    print(f"Downloaded {len(response.content) / 1_000_000:.1f} MB.")
    return zipfile.ZipFile(io.BytesIO(response.content))


def load_windmills(db: sqlite_utils.Database) -> None:
    airport_coords, airport_icaos = load_airport_coords(METAR_DB_FILE)
    print(f"Loaded {len(airport_icaos)} airports for proximity lookup.")

    zf = download_zip(WINDMILL_ZIP_URL)
    shp = io.BytesIO(zf.read("eolien_filtre.shp"))
    dbf = io.BytesIO(zf.read("eolien_filtre.dbf"))
    shx = io.BytesIO(zf.read("eolien_filtre.shx"))

    sf = shapefile.Reader(shp=shp, dbf=dbf, shx=shx)
    field_names = [f[0] for f in sf.fields[1:]]  # skip DeletionFlag

    print(f"Reading {len(sf)} records...")
    rows = []
    for rec in sf.shapeRecords():
        attrs = dict(zip(field_names, rec.record))

        # Extract and reproject geometry (Lambert 93 → WGS84)
        points = rec.shape.points
        if points:
            lon, lat = TO_WGS84.transform(points[0][0], points[0][1])
        else:
            lon, lat = None, None

        row = {k: attrs.get(k) for k in FIELDS_TO_KEEP}
        row["longitude"] = round(lon, 6) if lon is not None else None
        row["latitude"] = round(lat, 6) if lat is not None else None

        if lat is not None and lon is not None:
            icao, dist_km = nearest_airport(lat, lon, airport_coords, airport_icaos)
            row["nearest_airport"] = icao
            row["distance_km"] = dist_km
        else:
            row["nearest_airport"] = None
            row["distance_km"] = None

        rows.append(row)

    db["windmills"].drop(ignore=True)
    db["windmills"].insert_all(rows)
    print(f"Loaded {len(rows)} windmills into {DB_FILE}.")


def main() -> None:
    db = sqlite_utils.Database(DB_FILE)
    load_windmills(db)
    print("\nSample records:")
    for row in db.execute(
        "SELECT nom_parc, numero, ht_max, PU_NOMINAL, en_service, "
        "nearest_airport, distance_km, latitude, longitude "
        "FROM windmills WHERE nom_parc != '' LIMIT 5"
    ).fetchall():
        print(row)


if __name__ == "__main__":
    main()
