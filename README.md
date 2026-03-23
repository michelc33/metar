# METAR and Wind Turbine Power Estimation

A set of Python scripts to collect airport weather observations (METAR), load a national wind turbine registry, and estimate generated electrical power based on current wind conditions.

---

## Requirements

Python 3.11+, managed with [uv](https://github.com/astral-sh/uv).

```bash
uv sync
```

Dependencies: `requests`, `sqlite-utils`, `pyshp`, `pyproj`, `numpy`, `tabulate`.

---

## Data Sources

- **METAR observations**: NOAA — `https://tgftp.nws.noaa.gov/data/observations/metar/stations/{ICAO}.TXT`
- **Airport database**: open-aviation-data — `https://raw.githubusercontent.com/open-aviation-data/airports/main/data/airports.csv`
- **Wind turbine registry**: French government (RETN) — `https://www.data.gouv.fr/api/1/datasets/r/d26d21cb-5c39-42bd-8bd9-d1c4d84438f9`

---

## Scripts

### metardb.py

Fetches METAR weather observations for airports filtered by country, region, or type, and stores results in `metar.db`.

On first run, downloads and caches the full airport database (~38,000 airports) into the `airports` table.

```bash
# Fetch METAR for all large airports in France
uv run python metardb.py --country FR --type large_airport

# Fetch METAR for all airports in a region
uv run python metardb.py --country FR --region FR-33

# Force refresh of the airport database
uv run python metardb.py --country FR --refresh-airports
```

Filter options:

| Option | Description | Example |
|--------|-------------|---------|
| `--country` | ISO country code | `FR`, `DE`, `GB` |
| `--region` | Region code | `FR-33`, `FR-75` |
| `--type` | Airport type | `large_airport`, `medium_airport`, `small_airport` |
| `--refresh-airports` | Re-download airport database | — |


### windmilldb.py

Downloads the French national wind turbine registry (RETN shapefile), reprojects coordinates from Lambert 93 to WGS84, and stores turbine data in `windmill.db`. For each turbine, computes the nearest airport (ICAO code) and distance in km using the Haversine formula against all airports in `metar.db`.

Requires `metar.db` to exist with the `airports` table populated (run `metardb.py` first).

```bash
uv run python windmilldb.py
```


### windmill_report.py

Joins `windmill.db` and `metar.db` to produce a report of wind turbines with current wind conditions and estimated generated power. Only turbines marked `en_service = OUI` with a matching airport in the METAR table are included.

```bash
uv run python windmill_report.py
```

---

## Databases

### metar.db

**Table: airports**

| Column | Type | Description |
|--------|------|-------------|
| icao | text | ICAO airport code |
| iata | text | IATA airport code |
| name | text | Airport name |
| municipality | text | City |
| country | text | ISO country code |
| region | text | Region code |
| timezone | text | IANA timezone |
| airport_type | text | large/medium/small_airport |
| latitude | text | WGS84 latitude |
| longitude | text | WGS84 longitude |
| elevation | text | Elevation in feet |

**Table: metar**

| Column | Type | Description |
|--------|------|-------------|
| date | text | Observation date (YYYY-MM-DD) |
| time | text | Observation time (HH:MM:SS) |
| airport | text | ICAO code |
| wind_dir | text | Wind direction in degrees, or VRB |
| wind_speed | text | Wind speed in knots |
| clouds | text | Cloud cover (e.g. FEW020, BKN040, CAVOK, NSC) |

Cloud cover codes:

| Code | Meaning | Coverage |
|------|---------|----------|
| SKC / CLR / NSC | Clear / no significant cloud | 0 oktas |
| FEW | Few clouds | 1-2 oktas |
| SCT | Scattered | 3-4 oktas |
| BKN | Broken | 5-7 oktas |
| OVC | Overcast | 8 oktas |
| CAVOK | Ceiling and visibility OK | No cloud below 5000 ft |

The number following the code is the cloud base altitude in hundreds of feet (e.g. `OVC014` = overcast at 1400 ft).


### windmill.db

**Table: windmills**

| Column | Type | Coverage | Description |
|--------|------|----------|-------------|
| nom_parc | text | 51% | Wind farm name |
| numero | text | 34% | Turbine number within farm |
| id_mat | text | 71% | National turbine identifier |
| ht_max | text | 67% | Maximum height (m) |
| ht_mat | text | 48% | Mast height (m) |
| ht_nacelle | text | 22% | Nacelle height (m) |
| diam_rotor | text | 50% | Rotor diameter (m) |
| PU_NOMINAL | text | 65% | Nominal power (MW) |
| en_service | text | 75% | OUI if in service |
| etat_mat | text | 75% | Operational status |
| DEPT | text | 29% | Department number |
| INSEE_COM | text | 14% | Municipality INSEE code |
| NOM_COM | text | 4% | Municipality name |
| date_prod | text | 26% | First production date |
| DATE_REAL | text | 20% | Commissioning date |
| latitude | real | 100% | WGS84 latitude (reprojected from Lambert 93) |
| longitude | real | 100% | WGS84 longitude (reprojected from Lambert 93) |
| nearest_airport | text | 100% | ICAO code of nearest airport |
| distance_km | real | 100% | Distance to nearest airport (km) |

Coverage percentages reflect the source dataset (RETN). Many administrative fields are sparsely populated in the original registry.

---

## Power Estimation Model

The estimated generated power is computed from the turbine nominal power and the wind speed reported by the nearest airport.

```
cut-in speed  : 8 knots  (below this, no generation)
rated speed   : 15 knots (at or above this, full nominal power)
```

Between cut-in and rated speed, power scales cubically with wind speed:

```
wind < 8 kt   : P = 0
wind >= 15 kt : P = P_nominal
8 <= wind < 15: P = P_nominal * ((wind - 8) / (15 - 8))^3
```

The cubic law reflects the physical relationship between wind speed and kinetic energy (power in wind is proportional to v^3). The cut-in and rated speeds are simplified reference values; actual values vary by turbine model.

### Example

A turbine with nominal power of 2 MW at various wind speeds:

| Wind speed (kt) | Estimated power (MW) | % of nominal |
|-----------------|----------------------|--------------|
| 5 | 0.00 | 0% |
| 8 | 0.00 | 0% |
| 10 | 0.21 | 10% |
| 12 | 0.70 | 35% |
| 15 | 2.00 | 100% |
| 20 | 2.00 | 100% |

---

## Typical Workflow

```bash
# 1. Populate airport and METAR data for France
uv run python metardb.py --country FR

# 2. Load wind turbine registry and compute nearest airports
uv run python windmilldb.py

# 3. Generate power estimation report
uv run python windmill_report.py
```
