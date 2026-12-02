"""Measure fresh-process elapsed time and peak RSS for two appendzip checkouts on Linux."""

import argparse
import hashlib
import json
import os
import random
import shutil
import subprocess
import sys
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

CHILD = """
import json
import sys
from pathlib import Path
from time import perf_counter
from appendzip.appendzip import appendzip

start = perf_counter()
appendzip(Path(sys.argv[1]), Path(sys.argv[2]), "target")
elapsed = perf_counter() - start
with open("/proc/self/status") as status:
    peak_rss = next(int(line.split()[1]) for line in status if line.startswith("VmHWM:"))
print(json.dumps([elapsed, peak_rss]))
"""
ROOT = Path(__file__).resolve().parents[1]
BLOCK_SIZE = 1024 * 1024


def make_archive(path: Path, members: int, size: int, compressible: bool) -> None:
    random_bytes = random.Random(4)
    with ZipFile(path, "w", ZIP_DEFLATED) as archive:
        archive.writestr("target", b"original target")
        for index in range(members):
            with archive.open(f"keep-{index}", "w") as member:
                remaining = size
                while remaining:
                    count = min(remaining, BLOCK_SIZE)
                    member.write(b"A" * count if compressible else random_bytes.randbytes(count))
                    remaining -= count


def logical_contents(path: Path) -> dict[str, bytes]:
    with ZipFile(path) as archive:
        result = {}
        for info in archive.infolist():
            with archive.open(info) as member:
                result[info.filename] = hashlib.file_digest(member, "sha256").digest()
        return result


def measure(checkout: Path, archive: Path, source: Path) -> tuple[float, int]:
    process = subprocess.run(
        [sys.executable, "-c", CHILD, str(archive), str(source)],
        cwd=archive.parent,
        env=os.environ | {"PYTHONPATH": str(checkout / "src"), "TMPDIR": str(archive.parent)},
        text=True,
        check=True,
        capture_output=True,
    )
    seconds, rss_kib = json.loads(process.stdout)
    return float(seconds), int(rss_kib)


def run(baseline: Path, repeats: int) -> None:
    cases = [
        ("1,000 × 4 KiB random", 1000, 4096, False),
        ("1 × 32 MiB random", 1, 32 * BLOCK_SIZE, False),
        ("4 × 16 MiB compressible", 4, 16 * BLOCK_SIZE, True),
    ]
    with TemporaryDirectory() as directory:
        root = Path(directory)
        original, archive, source = [root / name for name in ("original.zip", "test.zip", "source")]
        source.write_bytes(random.Random(5).randbytes(BLOCK_SIZE))
        print(
            "| Input (plus 1 MiB replacement) | Original s | Rewrite s | Original MiB | Rewrite MiB |"
        )
        print("| --- | ---: | ---: | ---: | ---: |")
        for label, count, size, compressible in cases:
            make_archive(original, count, size, compressible)
            expected = logical_contents(original)
            with source.open("rb") as incoming:
                expected["target"] = hashlib.file_digest(incoming, "sha256").digest()
            timings: list[list[tuple[float, int]]] = [[], []]
            for repeat in range(repeats):
                for index in (repeat % 2, (repeat + 1) % 2):
                    checkout = (baseline, ROOT)[index]
                    shutil.copyfile(original, archive)
                    timings[index].append(measure(checkout, archive, source))
                    assert logical_contents(archive) == expected
            elapsed = [median(value[0] for value in version) for version in timings]
            rss = [median(value[1] for value in version) / 1024 for version in timings]
            print(
                f"| {label} | {elapsed[0]:.3f} | {elapsed[1]:.3f} | {rss[0]:.1f} | {rss[1]:.1f} |"
            )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path, help="checkout of the original implementation")
    parser.add_argument("--repeats", type=int, default=5)
    args = parser.parse_args()
    if args.repeats < 1:
        parser.error("--repeats must be positive")
    run(args.baseline.resolve(), args.repeats)
