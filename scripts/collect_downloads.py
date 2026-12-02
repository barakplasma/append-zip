"""Merge the public PyPI Stats daily counts into the repository's history."""

import argparse
import json
from datetime import date
from pathlib import Path
from urllib.request import Request, urlopen

API = "https://pypistats.org/api/packages/appendzip/overall?mirrors=false"
HISTORY = Path(__file__).resolve().parents[1] / "site" / "downloads.json"
MAX_RESPONSE = 1024 * 1024


def validate_count(day: object, count: object) -> tuple[str, int]:
    if not isinstance(day, str) or date.fromisoformat(day).isoformat() != day:
        raise ValueError(f"invalid download date {day!r}")
    if type(count) is not int or count < 0:
        raise ValueError(f"invalid download count for {day}")
    return day, count


def observations(payload: object) -> dict[str, int]:
    if not isinstance(payload, dict) or payload.get("package") != "appendzip":
        raise ValueError("unexpected PyPI Stats package")
    rows = payload.get("data")
    if not isinstance(rows, list):
        raise ValueError("invalid PyPI Stats data")
    counts: dict[str, int] = {}
    for row in rows:
        if not isinstance(row, dict) or row.get("category") != "without_mirrors":
            raise ValueError("unexpected PyPI Stats download category")
        day, count = validate_count(row.get("date"), row.get("downloads"))
        if day in counts and counts[day] != count:
            raise ValueError(f"conflicting download counts for {day}")
        counts[day] = count
    return counts


def update(history_path: Path, payload: object) -> dict[str, int]:
    history = json.loads(history_path.read_text(encoding="utf-8")) if history_path.exists() else {}
    if not isinstance(history, dict):
        raise ValueError("invalid stored download data")
    previous = dict(validate_count(day, count) for day, count in history.items())
    combined = previous | observations(payload)
    if combined != previous or not history_path.exists():
        text = json.dumps(combined, sort_keys=True, indent=2) + "\n"
        history_path.write_text(text, encoding="utf-8", newline="\n")
    return combined


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, help="read a saved API response")
    args = parser.parse_args()
    if args.input:
        raw = args.input.read_bytes()
    else:
        request = Request(API, headers={"User-Agent": "appendzip-download-history/1"})
        with urlopen(request, timeout=30) as response:
            raw = response.read(MAX_RESPONSE + 1)
    if len(raw) > MAX_RESPONSE:
        raise ValueError("PyPI Stats response exceeds the size limit")
    combined = update(HISTORY, json.loads(raw))
    print(f"Stored {len(combined)} daily download counts")


if __name__ == "__main__":
    main()
