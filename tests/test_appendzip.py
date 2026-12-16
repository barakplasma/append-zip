import errno
import importlib
import os
import stat
import struct
import warnings
import zipfile
from pathlib import Path

import pytest

from appendzip import appendzip

implementation = importlib.import_module("appendzip._core")


@pytest.fixture
def files(tmp_path):
    archive, source = tmp_path / "archive.zip", tmp_path / "source"
    with zipfile.ZipFile(archive, "w"):
        pass
    source.write_bytes(b"")
    return archive, source


def test_package_root_is_the_public_api():
    import appendzip as package

    assert package.appendzip is appendzip
    assert package.__all__ == ["appendzip"]
    assert not hasattr(package, "main")


def test_nested_empty_file_regression(files):
    archive, source = files
    appendzip(archive, source, "a/a")
    with zipfile.ZipFile(archive) as result:
        assert result.namelist() == ["a/a"]
        assert result.read("a/a") == b""


def test_one_byte_archive_comment_regression(files):
    archive, source = files
    with zipfile.ZipFile(archive, "a") as original:
        original.comment = b"\x00"
    appendzip(archive, source, "a")
    with zipfile.ZipFile(archive) as result:
        assert result.comment == b"\x00"


@pytest.mark.parametrize(
    "name",
    [
        pytest.param("报告/年度报告.pdf", id="chinese"),
        pytest.param("گزارش‌ها/گزارش.pdf", id="farsi"),
        pytest.param("מסמכים/日本語/קובץ.bin", id="mixed-scripts"),
    ],
)
def test_unicode_nested_binary_replacement(files, name):
    archive, source = files
    with zipfile.ZipFile(archive, "a") as original:
        original.writestr(name, b"old")
        original.writestr("a/b", b"\xff\x00\r\n")
    source.write_bytes(bytes(range(256)) * 4097)
    appendzip(str(archive), str(source), name)
    with zipfile.ZipFile(archive) as result:
        assert result.namelist() == ["a/b", name]
        assert result.read("a/b") == b"\xff\x00\r\n"
        assert result.read(name) == source.read_bytes()
        assert result.testzip() is None


def test_replaces_all_matches_and_keeps_other_duplicates(files):
    archive, source = files
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)
        with zipfile.ZipFile(archive, "a") as original:
            for name, data in [
                ("target", b"first"),
                ("other", b"one"),
                ("target", b"last"),
                ("other", b"two"),
                ("TARGET", b"case-sensitive"),
            ]:
                original.writestr(name, data)
    source.write_bytes(b"replacement")
    with warnings.catch_warnings():
        warnings.simplefilter("error", UserWarning)
        appendzip(archive, source, "target")
    with zipfile.ZipFile(archive) as result:
        assert [(info.filename, result.read(info)) for info in result.infolist()] == [
            ("other", b"one"),
            ("other", b"two"),
            ("TARGET", b"case-sensitive"),
            ("target", b"replacement"),
        ]


@pytest.mark.parametrize(
    "compression",
    [
        zipfile.ZIP_STORED,
        zipfile.ZIP_DEFLATED,
        zipfile.ZIP_BZIP2,
        zipfile.ZIP_LZMA,
        pytest.param(
            getattr(zipfile, "ZIP_ZSTANDARD", None),
            marks=pytest.mark.skipif(
                not hasattr(zipfile, "ZIP_ZSTANDARD"), reason="Zstandard needs Python 3.14"
            ),
        ),
    ],
)
def test_preserves_metadata_and_compression(files, compression):
    archive, source = files
    info = zipfile.ZipInfo("keep/שלום", (2001, 2, 3, 4, 5, 6))
    info.compress_type = compression
    info.create_system = 3
    info.external_attr = 0o100640 << 16
    info.internal_attr = 1
    info.extra = struct.pack("<HH3s", 0xCAFE, 3, b"xyz")
    info.comment = b"member\x00\xff"
    with zipfile.ZipFile(archive, "w") as original:
        original.comment = b"archive\x00\xff"
        original.writestr(info, b"payload")
        original.writestr("empty/", b"")
    with zipfile.ZipFile(archive) as original:
        before = original.getinfo(info.filename)
        directory = original.getinfo("empty/")
    appendzip(archive, source, "new")
    with zipfile.ZipFile(archive) as result:
        assert result.comment == b"archive\x00\xff"
        for old in (before, directory):
            new = result.getinfo(old.filename)
            for field in (
                "filename",
                "date_time",
                "compress_type",
                "create_system",
                "external_attr",
                "internal_attr",
                "extra",
                "comment",
                "CRC",
                "file_size",
            ):
                assert getattr(new, field) == getattr(old, field), field
        assert result.read(info.filename) == b"payload"
        assert result.getinfo("empty/").is_dir()


def test_zero_external_attributes(files):
    archive, source = files
    info = zipfile.ZipInfo("keep")
    with zipfile.ZipFile(archive, "w") as original:
        original.writestr(info, b"keep")
        info.external_attr = 0
    appendzip(archive, source, "new")
    with zipfile.ZipFile(archive) as result:
        assert result.getinfo("keep").external_attr == 0


def test_zip64_rewrites_sizes_and_offsets(files, monkeypatch):
    archive, source = files
    monkeypatch.setattr(zipfile, "ZIP64_LIMIT", 100)
    source.write_bytes(bytes(range(256)) * 2)
    with zipfile.ZipFile(archive, "w") as original:
        original.writestr("previous", b"xyz" * 100)
        original.writestr("after", b"123")
        extra = original.getinfo("previous").extra
    assert extra == b""  # ZIP64 extra is generated when the central directory is closed.
    with zipfile.ZipFile(archive) as original:
        assert original.getinfo("previous").extra.startswith(b"\x01\x00")
    appendzip(archive, source, "nested/added")
    appendzip(archive, source, "nested/added")
    with zipfile.ZipFile(archive) as result:
        assert result.testzip() is None
        assert result.read("previous") == b"xyz" * 100
        assert result.read("after") == b"123"
        assert result.read("nested/added") == source.read_bytes()
        extra = result.getinfo("previous").extra
        field_id, size = struct.unpack_from("<HH", extra)
        assert field_id == 1
        assert len(extra) == 4 + size


@pytest.mark.parametrize("failure_at", ["copy", "fsync", "replace"])
def test_failure_keeps_original_bytes_and_cleans_up(files, monkeypatch, failure_at):
    archive, source = files
    with zipfile.ZipFile(archive, "a") as original:
        original.writestr("keep", b"previous content")
    source.write_bytes(b"incoming")
    original_bytes = archive.read_bytes()
    original_paths = set(archive.parent.iterdir())

    def fail(*args, **kwargs):
        raise OSError(errno.EIO, f"injected {failure_at} failure")

    def partial_copy(_contents, output, _length):
        output.write(b"partially written")
        fail()

    if failure_at == "copy":
        monkeypatch.setattr(implementation.shutil, "copyfileobj", partial_copy)
    else:
        monkeypatch.setattr(implementation.os, failure_at, fail)
    with pytest.raises(OSError, match=f"injected {failure_at} failure"):
        appendzip(archive, source, "new")
    assert archive.read_bytes() == original_bytes
    assert set(archive.parent.iterdir()) == original_paths


@pytest.mark.parametrize("kind", ["invalid", "truncated", "crc", "nul", "offset", "size"])
def test_malformed_archive_survives(files, kind):
    archive, source = files
    with zipfile.ZipFile(archive, "w") as original:
        original.writestr("keep", b"previous content")
    data = archive.read_bytes()
    if kind == "invalid":
        data = b"invalid archive"
    elif kind == "truncated":
        data = data[:-5]
    elif kind == "crc":
        data = data.replace(b"previous content", b"corrupt! content")
    elif kind == "nul":
        data = data.replace(b"keep", b"k\x00ep")
    else:
        central_directory = data.index(b"PK\x01\x02")
        # Force a negative effective offset from the central directory's displacement.
        end = bytearray(data)
        eocd = data.index(b"PK\x05\x06")
        if kind == "offset":
            struct.pack_into("<I", end, eocd + 16, central_directory + 1)
        else:
            struct.pack_into("<I", end, central_directory + 24, 200)
        data = bytes(end)
    archive.write_bytes(data)
    with pytest.raises(zipfile.BadZipFile):
        appendzip(archive, source, "new")
    assert archive.read_bytes() == data
    assert not list(archive.parent.glob(".appendzip-*"))


@pytest.mark.parametrize(
    "name",
    [
        "",
        ".",
        "../outside",
        "one/../../outside",
        "/absolute",
        "C:/absolute",
        "C:relative",
        "\\\\server\\share",
        "one\\..\\outside",
        "a//b",
        "a/./b",
        "directory/",
        "nul.txt",
        "nested/COM¹.txt",
        "trailing. ",
        "file:stream",
        "one\x00two",
        "control\x1f",
        "\ud800",
    ],
)
def test_rejects_nonportable_member_names(files, name):
    archive, source = files
    before = archive.read_bytes()
    paths = set(archive.parent.iterdir())
    with pytest.raises(ValueError):
        appendzip(archive, source, name)
    assert archive.read_bytes() == before
    assert set(archive.parent.iterdir()) == paths


def test_unusual_existing_member_remains_in_archive(files):
    archive, source = files
    name = "legacy:name"
    with zipfile.ZipFile(archive, "a") as original:
        original.writestr(name, b"contained")
    appendzip(archive, source, "new")
    with zipfile.ZipFile(archive) as result:
        assert result.read(name) == b"contained"
    assert set(archive.parent.iterdir()) == {archive, source}


def test_missing_paths_and_non_string_name(files):
    archive, source = files
    missing = archive.parent / "missing"
    with pytest.raises(FileNotFoundError):
        appendzip(missing, source, "new")
    assert not missing.exists()
    with pytest.raises(FileNotFoundError):
        appendzip(archive, missing, "new")
    with pytest.raises(TypeError, match="arcname"):
        appendzip(archive, source, Path("new"))
    with pytest.raises(ValueError, match="destination must be a regular file"):
        appendzip(archive.parent, source, "new")
    with pytest.raises(ValueError, match="file to include must be a regular file"):
        appendzip(archive, archive.parent, "new")


def test_symlink_destination_is_rejected(files):
    archive, source = files
    alias = archive.with_name("alias.zip")
    before = archive.read_bytes()
    try:
        alias.symlink_to(archive)
    except (NotImplementedError, OSError):
        pytest.skip("creating symlinks is unavailable")
    with pytest.raises(ValueError, match="symlink"):
        appendzip(alias, source, "new")
    assert alias.is_symlink()
    assert archive.read_bytes() == before


@pytest.mark.skipif(os.name != "posix", reason="POSIX mode bits")
def test_preserves_archive_permission_bits(files):
    archive, source = files
    archive.chmod(0o640)
    appendzip(archive, source, "new")
    assert stat.S_IMODE(archive.stat().st_mode) == 0o640
