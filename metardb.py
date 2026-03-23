import argparse
import csv
import io
import re
import sqlite_utils
import requests
from datetime import datetime, date, time
from dataclasses import dataclass
from typing import Optional

# dddffKT, dddffGggKT, VRBffKT — all valid wind formats
WIND_RE = re.compile(r"(VRB|\d{3})(\d{2,3})(?:G\d{2,3})?KT")
# Cloud layers: FEW/SCT/BKN/OVC + altitude in hundreds of feet, optional CB/TCU suffix
CLOUD_RE = re.compile(r"(FEW|SCT|BKN|OVC)(\d{3})(?:CB|TCU)?")

AIRPORTS_CSV_URL = (
    "https://raw.githubusercontent.com/open-aviation-data/airports/main/data/airports.csv"
)
NOAA_URL = "https://tgftp.nws.noaa.gov/data/observations/metar/stations/{airport}.TXT"
REQUEST_TIMEOUT = 10


@dataclass
class MetarRecord:
    date: date
    time: time
    airport: str
    wind_speed: str
    wind_dir: str
    clouds: str  # e.g. "FEW020 OVC060", "CAVOK", "NSC"


def load_airports(db: sqlite_utils.Database) -> None:
    """Download the airports CSV and store it in the airports table."""
    print("Downloading airports database...")
    response = requests.get(AIRPORTS_CSV_URL, timeout=REQUEST_TIMEOUT)
    response.raise_for_status()

    reader = csv.DictReader(io.StringIO(response.text))
    rows = [
        {
            "icao": r["icao"],
            "iata": r["iata"],
            "name": r["name"],
            "municipality": r["municipality"],
            "country": r["country"],
            "region": r["region"],
            "timezone": r["timezone"],
            "airport_type": r["airport_type"],
            "latitude": r["latitude"],
            "longitude": r["longitude"],
            "elevation": r["elevation"],
        }
        for r in reader
        if r["icao"]  # skip entries without ICAO code
    ]

    db["airports"].insert_all(rows, replace=True)
    print(f"Loaded {len(rows)} airports.")


def query_airports(
    db: sqlite_utils.Database,
    country: Optional[str] = None,
    region: Optional[str] = None,
    airport_type: Optional[str] = None,
) -> list[dict]:
    """Query airports from the local DB with optional filters."""
    conditions = []
    params = []

    if country:
        conditions.append("country = ?")
        params.append(country.upper())
    if region:
        conditions.append("region = ?")
        params.append(region.upper())
    if airport_type:
        conditions.append("airport_type = ?")
        params.append(airport_type)

    where = f"WHERE {' AND '.join(conditions)}" if conditions else ""
    return list(db.execute(f"SELECT * FROM airports {where}", params).fetchall())


def get_metar_data(airport: str) -> MetarRecord:
    url = NOAA_URL.format(airport=airport)
    response = requests.get(url, timeout=REQUEST_TIMEOUT)
    response.raise_for_status()

    lines = response.text.strip().split("\n")
    if len(lines) < 2:
        raise ValueError(f"Unexpected response format for {airport}")

    date_str, time_str = lines[0].split(" ")
    obs_date = datetime.strptime(date_str, "%Y/%m/%d").date()
    obs_time = datetime.strptime(time_str, "%H:%M").time()

    match = WIND_RE.search(lines[1])
    if not match:
        raise ValueError(f"No wind field found in: {lines[1]!r}")

    wind_dir = match.group(1)   # e.g. '060' or 'VRB'
    wind_speed = match.group(2)[:2]  # first 2 digits (ignore 3-digit speeds > 99kt)

    metar_line = lines[1]
    if "CAVOK" in metar_line:
        clouds = "CAVOK"
    elif "NSC" in metar_line or "SKC" in metar_line or "CLR" in metar_line:
        clouds = "NSC"
    else:
        layers = CLOUD_RE.findall(metar_line)  # [('FEW', '020'), ('OVC', '060'), ...]
        clouds = " ".join(f"{cover}{alt}" for cover, alt in layers) if layers else "NSC"

    return MetarRecord(
        date=obs_date,
        time=obs_time,
        airport=airport,
        wind_speed=wind_speed,
        wind_dir=wind_dir,
        clouds=clouds,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Fetch METAR data for airports.")
    parser.add_argument("--country", help="Filter airports by country code (e.g. FR)")
    parser.add_argument("--region", help="Filter airports by region code (e.g. FR-33)")
    parser.add_argument(
        "--type",
        dest="airport_type",
        help="Filter by airport type: large_airport, medium_airport, small_airport",
    )
    parser.add_argument(
        "--refresh-airports",
        action="store_true",
        help="Force re-download of the airports database",
    )
    args = parser.parse_args()

    db = sqlite_utils.Database("metar.db")

    if args.refresh_airports or "airports" not in db.table_names():
        load_airports(db)

    if not any([args.country, args.region, args.airport_type]):
        print("No filter provided. Use --country, --region, or --type to select airports.")
        print("Example: uv run python metardb.py --country FR --type large_airport")
        return

    airports = query_airports(db, args.country, args.region, args.airport_type)
    if not airports:
        print("No airports found matching the given filters.")
        return

    print(f"Found {len(airports)} airports. Fetching METAR data...")

    db["metar"].drop(ignore=True)

    cols = db.execute("PRAGMA table_info(airports)").fetchall()
    col_names = [c[1] for c in cols]

    for row in airports:
        airport_dict = dict(zip(col_names, row))
        icao = airport_dict["icao"]
        try:
            record = get_metar_data(icao)
            db["metar"].insert(record.__dict__)
            print(f"  {icao} ({airport_dict['name']}): wind {record.wind_dir}° @ {record.wind_speed}kt | clouds: {record.clouds}")
        except requests.HTTPError:
            print(f"  {icao}: no METAR available")
        except requests.RequestException as e:
            print(f"  {icao}: network error — {e}")
        except ValueError as e:
            print(f"  {icao}: parse error — {e}")


if __name__ == "__main__":
    main()
