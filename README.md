# appendzip

[![CI](https://github.com/barakplasma/append-zip/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/barakplasma/append-zip/actions/workflows/ci.yml)
[![Line coverage](https://barakplasma.github.io/append-zip/coverage.svg)](https://github.com/barakplasma/append-zip/actions/workflows/ci.yml)
[![PyPI version](https://img.shields.io/pypi/v/appendzip)](https://pypi.org/project/appendzip/)
[![Monthly PyPI downloads](https://img.shields.io/pypi/dm/appendzip)](https://barakplasma.github.io/append-zip/)
[![MIT license](https://img.shields.io/badge/license-MIT-blue)](LICENSE.txt)

Add or replace a file in an existing ZIP archive. The library uses only the Python standard library.

```sh
python -m pip install appendzip
```

```python
from pathlib import Path

from appendzip import appendzip

appendzip(Path("backup.zip"), Path("report.pdf"), "报告/年度报告.pdf")
appendzip(Path("backup.zip"), Path("report.pdf"), "گزارش‌ها/گزارش.pdf")
```

`appendzip(dest, file_to_include, arcname)` returns `None` and accepts strings and path-like objects for both filesystem paths. Create an empty archive with `zipfile.ZipFile(dest, "w")` if you are starting from scratch.

Version 1.0.0 supports CPython 3.11–3.14 on Linux, Windows, and macOS. Python 3.6–3.10, previously allowed by the package metadata, have reached upstream end of support. The new minimum keeps the supported matrix on Python branches receiving security fixes.

### Upgrading from 0.1

Version 1.0.0 breaks the 0.1 import path. Import the function from the package root:

```python
import appendzip

appendzip.appendzip("backup.zip", "report.pdf", "report.pdf")
```

`from appendzip.appendzip import appendzip` and the placeholder `appendzip.main()` no longer exist.

## What happens to the archive

- Each call removes all existing file entries with the exact, case-sensitive target name and writes one replacement at the end. Repeated writes to that name use the latest file. Unrelated entries and duplicates retain their order.
- Unrelated member bytes, compression methods, timestamps, permission attributes, comments, and non-ZIP64 central-directory extra fields are carried forward. The archive comment is preserved. Recompression and ZIP64 bookkeeping can change compressed bytes, header fields, and offsets.
- Input and retained members are streamed into a temporary ZIP in the destination directory. After the writer closes and the temporary file is synced, `os.replace` commits the new archive. A failure before that step leaves the original intact and removes the temporary file during normal exception handling.
- New member names use forward-slash-separated relative paths, including nested and Unicode names. Absolute paths, dot components, empty components, backslashes, drive prefixes, control characters, and other Windows-invalid names raise `ValueError`. The rewrite never extracts archive members onto the filesystem.

See the [design and limitations](docs/design.md), [development and release instructions](docs/development.md), and [PyPI download dashboard](https://barakplasma.github.io/append-zip/).
