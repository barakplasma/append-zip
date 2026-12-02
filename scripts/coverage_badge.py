"""Write the Pages coverage badge from coverage.py's XML report."""

import sys
from pathlib import Path
from xml.etree import ElementTree


def main(report: Path, output: Path) -> None:
    root = ElementTree.parse(report).getroot()
    percent = float(root.attrib["line-rate"]) * 100
    output.write_text(
        f"""<svg xmlns="http://www.w3.org/2000/svg" width="112" height="20"
  role="img" aria-label="Line coverage: {percent:.1f}%">
  <rect width="112" height="20" rx="3" fill="#404950"/>
  <path fill="#246a45" d="M63 0h46a3 3 0 0 1 3 3v14a3 3 0 0 1-3 3H63z"/>
  <g fill="white" font-family="sans-serif" font-size="11" text-anchor="middle">
    <text x="32" y="14">coverage</text><text x="87" y="14">{percent:.1f}%</text>
  </g>
</svg>
""",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
