"""Replace a member in an existing ZIP archive."""

import copy
import os
import pathlib
import shutil
import stat
import struct
import tempfile
import warnings
import zipfile

_BUFFER_SIZE = 128 * 1024
_WINDOWS_DEVICES = {"CON", "PRN", "AUX", "NUL", "CONIN$", "CONOUT$"} | {
    f"{prefix}{number}" for prefix in ("COM", "LPT") for number in "123456789¹²³"
}


def _validate_name(arcname: str) -> None:
    if not isinstance(arcname, str):
        raise TypeError("arcname must be a string")
    if any(
        part in {"", ".", ".."}
        or part.endswith((" ", "."))
        or part.partition(".")[0].rstrip().upper() in _WINDOWS_DEVICES
        or any(ord(char) < 32 or char in '<>:"\\|?*' for char in part)
        for part in arcname.split("/")
    ):
        raise ValueError("arcname must be a portable relative ZIP file path")
    arcname.encode("utf-8")


def _without_zip64(extra: bytes) -> bytes:
    """Keep extra fields whose values aren't tied to the original ZIP layout."""
    fields = bytearray()
    offset = 0
    while len(extra) - offset >= 4:
        field_id, size = struct.unpack_from("<HH", extra, offset)
        end = offset + 4 + size
        if field_id != 1:
            fields.extend(extra[offset:end])
        offset = end
    fields.extend(extra[offset:])
    return bytes(fields)


def appendzip(
    dest: str | os.PathLike[str], file_to_include: str | os.PathLike[str], arcname: str
) -> None:
    """Add a file or replace every occurrence of its name in an existing ZIP.

    A successful call leaves one entry for arcname at the end of the archive.
    Invalid names raise ValueError, malformed ZIPs raise zipfile.BadZipFile,
    and filesystem errors propagate as OSError subclasses.
    """
    _validate_name(arcname)
    destination = pathlib.Path(dest).absolute()
    source = pathlib.Path(file_to_include).absolute()
    mode = destination.lstat().st_mode
    if not stat.S_ISREG(mode):
        raise ValueError("destination must be a regular file (not a symlink)")
    if not stat.S_ISREG(source.stat().st_mode):
        raise ValueError("file to include must be a regular file")

    temporary_path: pathlib.Path | None = None
    try:
        with zipfile.ZipFile(destination) as original, source.open("rb") as incoming:
            new_member = zipfile.ZipInfo.from_file(source, arcname, strict_timestamps=False)
            new_member.compress_type = zipfile.ZIP_DEFLATED

            with tempfile.NamedTemporaryFile(
                mode="w+b", dir=destination.parent, prefix=".appendzip-", delete=False
            ) as temporary:
                temporary_path = pathlib.Path(temporary.name)
                with zipfile.ZipFile(temporary, "w", allowZip64=True) as replacement:
                    replacement.comment = original.comment
                    seen: set[str] = set()
                    for member in original.infolist():
                        if member.orig_filename == arcname:
                            continue
                        if member.header_offset < 0:
                            raise zipfile.BadZipFile("negative ZIP member header offset")
                        if "\0" in member.orig_filename:
                            raise zipfile.BadZipFile("NUL in existing ZIP member name")
                        copied = copy.copy(member)
                        copied.filename = member.orig_filename
                        copied.extra = _without_zip64(copied.extra)
                        # zipfile warns when opening the writer for a duplicate.
                        # Preserve unrelated duplicates without warning callers.
                        with warnings.catch_warnings():
                            if copied.filename in seen:
                                warnings.filterwarnings(
                                    "ignore", message=r"Duplicate name:", category=UserWarning
                                )
                            output = replacement.open(copied, "w")
                        with output, original.open(member) as contents:
                            shutil.copyfileobj(contents, output, _BUFFER_SIZE)
                        if copied.file_size != member.file_size:
                            raise zipfile.BadZipFile(
                                f"incorrect size for ZIP member {member.filename!r}"
                            )
                        copied.external_attr = member.external_attr
                        seen.add(copied.filename)
                    with replacement.open(new_member, "w") as output:
                        shutil.copyfileobj(incoming, output, _BUFFER_SIZE)
                temporary.flush()
                if os.name == "posix":
                    os.chmod(temporary_path, mode & 0o777)
                os.fsync(temporary.fileno())
        os.replace(temporary_path, destination)
        temporary_path = None
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)
