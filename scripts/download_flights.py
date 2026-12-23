"""Download monthly flight files from the US Bureau of Transportation Statistics.

    python scripts/download_flights.py --year 2025 --months 1-12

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
URL = (
    "https://transtats.bts.gov/PREZIP/"
    "On_Time_Reporting_Carrier_On_Time_Performance_1987_present_{year}_{month}.zip"
)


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


def download(url: str, target: Path) -> None:
    # Write to a temporary name first, so an interrupted download is never
    # mistaken for a finished one.
    partial = target.with_suffix(".part")
    with urllib.request.urlopen(url, timeout=120) as response, partial.open("wb") as file:
        shutil.copyfileobj(response, file)
    partial.rename(target)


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
    for month in args.months:
        target = RAW / f"flights_{args.year}_{month:02d}.zip"
        if not target.exists():
            print(f"Downloading {target.name}")
            download(URL.format(year=args.year, month=month), target)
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
