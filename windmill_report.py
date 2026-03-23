import sqlite_utils
from tabulate import tabulate

WINDMILL_DB = "windmill.db"
METAR_DB = "metar.db"

CUT_IN_KT = 8    # below this speed: no generation
RATED_KT = 15    # at or above this speed: full nominal power


def estimated_power(nominal_mw: float, wind_speed_str: str) -> float:
    """
    Estimate generated power from nominal power and wind speed (knots).
    Uses cubic interpolation between cut-in and rated speed.
    """
    try:
        speed = float(wind_speed_str)
    except (ValueError, TypeError):
        return 0.0

    if speed < CUT_IN_KT:
        return 0.0
    if speed >= RATED_KT:
        return nominal_mw
    return nominal_mw * ((speed - CUT_IN_KT) / (RATED_KT - CUT_IN_KT)) ** 3


def main() -> None:
    db = sqlite_utils.Database(WINDMILL_DB)
    db.execute(f"ATTACH DATABASE '{METAR_DB}' AS metar")

    rows = db.execute("""
        SELECT
            w.nom_parc,
            w.numero,
            w.nearest_airport,
            ROUND(w.distance_km, 1)  AS distance_km,
            w.PU_NOMINAL             AS power_MW,
            w.en_service,
            m.wind_dir,
            m.wind_speed,
            m.clouds,
            m.date,
            m.time
        FROM windmills w
        INNER JOIN metar.metar m ON w.nearest_airport = m.airport
        WHERE w.en_service = 'OUI'
        ORDER BY w.nearest_airport, w.nom_parc, w.numero
    """).fetchall()

    if not rows:
        print("No matching data. Make sure metardb.py has been run with a filter that covers the airports in windmill.db.")
        return

    total_installed = 0.0
    total_estimated = 0.0
    output_rows = []

    for r in rows:
        nominal = float(r[4]) if r[4] not in (None, "") else 0.0
        est = estimated_power(nominal, r[7])
        total_installed += nominal
        total_estimated += est
        output_rows.append((*r, round(est, 3)))

    headers = [
        "Wind farm", "Turbine", "Airport", "Dist (km)",
        "Nominal (MW)", "In service", "Wind dir (°)", "Wind speed (kt)",
        "Clouds", "Date", "Time", "Est. power (MW)",
    ]

    print(f"Windmills with METAR data — {len(output_rows)} turbines matched\n")
    print(tabulate(output_rows, headers=headers, tablefmt="simple"))
    print(f"\nTotal installed power:  {total_installed:.2f} MW")
    print(f"Total estimated output: {total_estimated:.2f} MW  ({100 * total_estimated / total_installed:.1f}% of installed)")


if __name__ == "__main__":
    main()
