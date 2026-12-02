"""Check an installed distribution in a fresh virtual environment."""

from importlib.metadata import distribution
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from appendzip.appendzip import appendzip


def main(version: str) -> None:
    package = distribution("appendzip")
    assert package.version == version
    assert not package.requires
    with TemporaryDirectory() as directory:
        archive, source = Path(directory) / "sample.zip", Path(directory) / "sample.bin"
        payload = b"\x00\r\n\xff"
        source.write_bytes(payload)
        with ZipFile(archive, "w") as result:
            result.writestr("old", b"old")
        appendzip(archive, source, "nested/שלום.bin")
        with ZipFile(archive) as result:
            assert result.namelist() == ["old", "nested/שלום.bin"]
            assert result.read("old") == b"old"
            assert result.read("nested/שלום.bin") == payload


if __name__ == "__main__":
    import sys

    main(sys.argv[1])
