"""Exercise appendzip's public rewrite and rollback behavior with bounded byte inputs."""

import sys
import warnings
import zlib
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZIP_STORED, BadZipFile, ZipFile

import atheris

with atheris.instrument_imports():
    from appendzip.appendzip import appendzip

MAX_INPUT = 16 * 1024
MAX_EXPANDED = 256 * 1024
MAX_MEMBERS = 64
NAME = "nested/שלום"
PAYLOAD = b"\x00\r\n\xff"
INVALID_ZIP = (
    BadZipFile,
    EOFError,
    NotImplementedError,
    RuntimeError,
    UnicodeError,
    ValueError,
    zlib.error,
)


def exercise(data, root):
    if len(data) > MAX_INPUT:
        return
    archive, source = root / "sample.zip", root / "source"
    archive.write_bytes(data)
    try:
        with ZipFile(archive) as incoming:
            members = incoming.infolist()
            if len(members) > MAX_MEMBERS or sum(info.file_size for info in members) > MAX_EXPANDED:
                return
            if any(info.compress_type not in {ZIP_STORED, ZIP_DEFLATED} for info in members):
                return
    except INVALID_ZIP:
        pass
    try:
        appendzip(archive, source, NAME)
    except INVALID_ZIP:
        assert archive.read_bytes() == data
    else:
        with ZipFile(archive) as result:
            assert result.read(NAME) == PAYLOAD
            assert result.testzip() is None
    assert not list(root.glob(".appendzip-*"))


def seed_corpus(destination):
    destination.mkdir(parents=True, exist_ok=True)
    with ZipFile(destination / "empty", "w"):
        pass
    with warnings.catch_warnings():
        warnings.filterwarnings("ignore", message=r"Duplicate name:", category=UserWarning)
        with ZipFile(destination / "members", "w", compression=ZIP_DEFLATED) as sample:
            sample.comment = b"sample"
            sample.writestr(NAME, b"first")
            sample.writestr("nested/other", b"keep")
            sample.writestr(NAME, b"second")
    (destination / "truncated").write_bytes((destination / "members").read_bytes()[:-10])


def main():
    if len(sys.argv) == 3 and sys.argv[1] == "--seed":
        seed_corpus(Path(sys.argv[2]))
        return
    with TemporaryDirectory() as directory:
        root = Path(directory)
        (root / "source").write_bytes(PAYLOAD)
        atheris.Setup(sys.argv, lambda data: exercise(data, root), enable_python_coverage=True)
        atheris.Fuzz()


if __name__ == "__main__":
    main()
