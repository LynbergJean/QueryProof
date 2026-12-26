"""Download the flight and ticket price files from the US Bureau of Transportation Statistics.

    python scripts/download_flights.py --year 2025 --months 1-12

There is one flight file for each month and one ticket price file for each quarter.
The government stopped making these ticket price files after June 2025.

Files go to data/raw/ and are skipped if already there. Each file's checksum is
compared with data/checksums.json, so you know if the government has revised a
file since the eval results in this repository were produced.
"""

import argparse
import hashlib
import json
import shutil
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
CHECKSUMS = ROOT / "data" / "checksums.json"
SITE = "https://transtats.bts.gov/PREZIP/"
LAST_FARES = (2025, 2)


def flight_files(year: int, months: list[int]) -> dict[str, str]:
    """Our name for each monthly flight file, and its address."""
    source = "On_Time_Reporting_Carrier_On_Time_Performance_1987_present"
    return {f"flights_{year}_{m:02d}.zip": f"{SITE}{source}_{year}_{m}.zip" for m in months}


def fare_files(year: int, months: list[int]) -> dict[str, str]:
    """The same for the quarterly ticket price files that cover those months."""
    source = "Origin_and_Destination_Survey_DB1BMarket"
    quarters = sorted({(month + 2) // 3 for month in months})
    return {
        f"fares_{year}_q{q}.zip": f"{SITE}{source}_{year}_{q}.zip"
        for q in quarters if (year, q) <= LAST_FARES
    }


def parse_months(text: str) -> list[int]:
    """Turn "1-3,7" into [1, 2, 3, 7]."""
    months: set[int] = set()
    for part in text.split(","):
        first, _, last = part.partition("-")
        months.update(range(int(first), int(last or first) + 1))
    if not months <= set(range(1, 13)):
        raise argparse.ArgumentTypeError("months must be between 1 and 12")
    return sorted(months)


def sha256(path: Path) -> str:
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def download(url: str | urllib.request.Request, target: Path, attempts: int = 3) -> None:
    """Save a file, trying again if the connection drops before all of it arrives."""
    partial = target.with_suffix(".part")
    for _ in range(attempts):
        with urllib.request.urlopen(url, timeout=300) as response, partial.open("wb") as file:
            shutil.copyfileobj(response, file)
            expected = response.headers["Content-Length"]
        size = partial.stat().st_size
        if expected is None or size == int(expected):
            partial.rename(target)
            return
        print(f"  {target.name}: got {size:,} of {int(expected):,} bytes")
    partial.unlink()
    raise SystemExit(f"{target.name} was cut off {attempts} times. Run this again later.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--year", type=int, default=2025)
    parser.add_argument("--months", type=parse_months, default="1-12")
    parser.add_argument(
        "--update-checksums", action="store_true", help="accept the files as they are now"
    )
    args = parser.parse_args()

    RAW.mkdir(parents=True, exist_ok=True)
    known = json.loads(CHECKSUMS.read_text()) if CHECKSUMS.exists() else {}
    files = flight_files(args.year, args.months) | fare_files(args.year, args.months)
    for name, url in files.items():
        target = RAW / name
        if not target.exists():
            print(f"Downloading {name}")
            download(url, target)
        digest = sha256(target)
        if args.update_checksums:
            known[target.name] = digest
        elif target.name not in known:
            print(f"  {target.name}: no saved checksum to compare with")
        elif known[target.name] != digest:
            print(f"  WARNING: {target.name} differs from the file the saved results used")
        else:
            print(f"  {target.name}: checksum matches")
    if args.update_checksums:
        CHECKSUMS.write_text(json.dumps(known, indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    main()
