"""Build the four small tables in data/seed/ from their public sources.

    python scripts/build_seeds.py

You normally don't need this: the results are committed. The FAA and OurAirports
files change every day, so rebuilding them on each machine would give everyone a
slightly different database. Saving them once keeps eval results comparable.

Privacy: the FAA file lists the names and home addresses of aircraft owners.
Only facts about the aircraft are kept.
"""

import csv
import gzip
import io
import math
import shutil
import urllib.request
import zipfile
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
SEED = ROOT / "data" / "seed"
YEAR = 2025

SOURCES = {
    "carriers.csv": "https://transtats.bts.gov/Download_Lookup.asp?Y11x72=Y_haVdhR_PNeeVRef",
    "faa_registry.zip": "https://registry.faa.gov/database/ReleasableAircraft.zip",
    "airports.csv": "https://raw.githubusercontent.com/davidmegginson/ourairports-data/main/airports.csv",
    "stations.txt": "https://noaa-ghcn-pds.s3.amazonaws.com/ghcnd-stations.txt",
    f"weather_{YEAR}.csv.gz": f"https://noaa-ghcn-pds.s3.amazonaws.com/csv.gz/by_year/{YEAR}.csv.gz",
}

# A station further away than this says little about conditions at the airport.
MAX_STATION_KM = 25
# Airports whose code changed after 2025: the code in the flight data, the code
# in today's airport list, and the name the airport had at the time.
RENAMED_AIRPORTS = {"PBI": ("DJT", "Palm Beach International Airport")}
# NOAA stores these in tenths (of a millimetre, a degree, a metre per second).
WEATHER_FIELDS = {
    "PRCP": ("precip_mm", 10),
    "SNOW": ("snowfall_mm", 1),
    "SNWD": ("snow_depth_mm", 1),
    "TMAX": ("temp_max_c", 10),
    "TMIN": ("temp_min_c", 10),
    "AWND": ("avg_wind_mps", 10),
}


def fetch_sources() -> None:
    for name, url in SOURCES.items():
        target = RAW / name
        if target.exists():
            continue
        print(f"Downloading {name}")
        # The FAA site refuses Python's default browser name.
        request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        partial = target.with_suffix(".part")
        with urllib.request.urlopen(request, timeout=300) as response, partial.open("wb") as file:
            shutil.copyfileobj(response, file)
        partial.rename(target)


def clean_tail(tail: str) -> str:
    """Allegiant reports its planes without the leading "N", so put it back."""
    return "N" + tail if tail[:1].isdigit() else tail


def scan_month(path: Path) -> tuple[set[str], set[str], dict[str, tuple]]:
    """Find every airline, plane and airport that appears in one month of flights."""
    carriers, tails, airports = set(), set(), {}
    with zipfile.ZipFile(path) as archive:
        name = next(n for n in archive.namelist() if n.endswith(".csv"))
        with archive.open(name) as raw:
            reader = csv.reader(io.TextIOWrapper(raw, "utf-8"))
            col = {name: i for i, name in enumerate(next(reader))}
            carrier, tail = col["Reporting_Airline"], col["Tail_Number"]
            ends = [
                [col[side + field] for field in ("", "CityName", "State", "StateName")]
                for side in ("Origin", "Dest")
            ]
            for row in reader:
                carriers.add(row[carrier])
                tails.add(row[tail])
                for code, city, state, state_name in ends:
                    airports[row[code]] = (row[city], row[state], row[state_name])
    return carriers, {clean_tail(tail) for tail in tails if tail}, airports


def write_seed(name: str, header: list[str], rows) -> None:
    with (SEED / f"{name}.csv").open("w", newline="") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(header)
        writer.writerows(rows)


def build_airlines(carriers: set[str]) -> None:
    with (RAW / "carriers.csv").open(encoding="utf-8-sig") as file:
        names = {row["Code"]: row["Description"] for row in csv.DictReader(file)}
    write_seed("airlines", ["carrier_code", "airline_name"], [(c, names[c]) for c in sorted(carriers)])


def build_airports(codes: dict[str, tuple]) -> dict[str, tuple[float, float]]:
    with (RAW / "airports.csv").open(encoding="utf-8") as file:
        reference = {
            row["iata_code"]: row
            for row in csv.DictReader(file)
            if row["iata_code"] and row["type"] != "closed"
        }
    rows, positions = [], {}
    for code in sorted(codes):
        city, state, state_name = codes[code]
        # The source repeats the state in the city: "Miami, FL".
        city = city.rsplit(",", 1)[0]
        current_code, old_name = RENAMED_AIRPORTS.get(code, (code, None))
        found = reference.get(current_code)
        if not found:
            print(f"  no location for airport {code} ({city}, {state})")
            rows.append((code, "", city, state, state_name, "", "", ""))
            continue
        latitude = round(float(found["latitude_deg"]), 6)
        longitude = round(float(found["longitude_deg"]), 6)
        positions[code] = (latitude, longitude)
        rows.append(
            (code, old_name or found["name"], city, state, state_name, latitude, longitude, found["elevation_ft"])
        )
    write_seed(
        "airports",
        ["airport_code", "airport_name", "city", "state_code", "state_name",
         "latitude", "longitude", "elevation_ft"],
        rows,
    )
    return positions


def build_aircraft(tails: set[str]) -> None:
    def table(archive: zipfile.ZipFile, name: str):
        text = io.TextIOWrapper(archive.open(name), "utf-8-sig")
        return csv.DictReader(text)

    with zipfile.ZipFile(RAW / "faa_registry.zip") as archive:
        models = {row["CODE"].strip(): row for row in table(archive, "ACFTREF.txt")}
        # The FAA leaves off the "N" that starts every US tail number.
        registry = {
            "N" + row["N-NUMBER"].strip(): (row["MFR MDL CODE"].strip(), row["YEAR MFR"].strip())
            for row in table(archive, "MASTER.txt")
        }
    rows = []
    for tail in sorted(tails):
        if tail not in registry:
            rows.append((tail, "", "", "", "", "", 0))
            continue
        code, year = registry[tail]
        model = models[code]
        rows.append(
            (tail, model["MFR"].strip(), model["MODEL"].strip(), year,
             int(model["NO-ENG"]), int(model["NO-SEATS"]), 1)
        )
    print(f"  aircraft found in the FAA registry: {sum(r[-1] for r in rows)} of {len(rows)}")
    write_seed(
        "aircraft",
        ["tail_number", "manufacturer", "model", "year_built", "engine_count",
         "seat_count", "in_faa_registry"],
        rows,
    )


def distance_km(a: tuple[float, float], b: tuple[float, float]) -> float:
    lat1, lon1, lat2, lon2 = map(math.radians, (*a, *b))
    h = (math.sin((lat2 - lat1) / 2) ** 2
         + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2)
    return 6371 * 2 * math.asin(math.sqrt(h))


def build_weather(airports: dict[str, tuple[float, float]]) -> None:
    # "W" in the third position marks staffed or automated US weather stations,
    # which are usually on the airfield. Volunteer gauges are skipped.
    stations = {}
    with (RAW / "stations.txt").open(encoding="utf-8") as file:
        for line in file:
            if line[2] == "W":
                stations[line[:11]] = (float(line[12:20]), float(line[21:30]))
    nearby = {
        code: sorted(
            (distance_km(position, where), station)
            for station, where in stations.items()
            if abs(position[0] - where[0]) < 0.5 and distance_km(position, where) <= MAX_STATION_KM
        )
        for code, position in airports.items()
    }
    wanted = {station for options in nearby.values() for _, station in options}

    readings: dict[str, dict[str, dict]] = defaultdict(lambda: defaultdict(dict))
    with gzip.open(RAW / f"weather_{YEAR}.csv.gz", "rt") as file:
        for line in file:
            if line[:11] not in wanted:
                continue
            station, day, element, value, _, quality, *_ = line.split(",")
            # A quality flag means the reading failed one of NOAA's checks.
            if element in WEATHER_FIELDS and not quality:
                field, divisor = WEATHER_FIELDS[element]
                readings[station][day][field] = int(value) / divisor if divisor > 1 else int(value)

    fields = [field for field, _ in WEATHER_FIELDS.values()]
    rows, without = [], []
    for code in sorted(airports):
        # Nearest station that reported both rain and temperature on most days.
        station = next(
            (s for _, s in nearby[code]
             if sum("precip_mm" in d and "temp_max_c" in d for d in readings[s].values()) >= 300),
            None,
        )
        if station is None:
            without.append(code)
            continue
        for day, values in sorted(readings[station].items()):
            date = f"{day[:4]}-{day[4:6]}-{day[6:]}"
            rows.append((code, date, station, *(values.get(field, "") for field in fields)))
    print(f"  weather for {len(airports) - len(without)} of {len(airports)} airports; none for {without}")
    write_seed("airport_weather", ["airport_code", "weather_date", "station_id", *fields], rows)


def main() -> None:
    SEED.mkdir(parents=True, exist_ok=True)
    fetch_sources()
    months = sorted(RAW.glob(f"flights_{YEAR}_*.zip"))
    if len(months) != 12:
        raise SystemExit("Run scripts/download_flights.py for all 12 months first.")
    carriers, tails, codes = set(), set(), {}
    with ProcessPoolExecutor() as pool:
        for month_carriers, month_tails, month_airports in pool.map(scan_month, months):
            carriers |= month_carriers
            tails |= month_tails
            codes |= month_airports
    print(f"{len(carriers)} airlines, {len(codes)} airports, {len(tails)} aircraft")
    build_airlines(carriers)
    positions = build_airports(codes)
    build_aircraft(tails)
    build_weather(positions)


if __name__ == "__main__":
    main()
