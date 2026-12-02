import json
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

import pytest

spec = spec_from_file_location(
    "collect_downloads", Path(__file__).resolve().parents[1] / "scripts" / "collect_downloads.py"
)
collector = module_from_spec(spec)
spec.loader.exec_module(collector)


def response(*observations):
    return {
        "package": "appendzip",
        "data": [
            {"category": "without_mirrors", "date": day, "downloads": count}
            for day, count in observations
        ],
    }


def test_merges_by_date_without_pruning(tmp_path):
    history = tmp_path / "history.json"
    history.write_text('{"2023-01-01": 20, "2025-02-01": 1}', encoding="utf-8")
    payload = response(("2025-02-03", 2), ("2025-02-01", 3), ("2025-02-03", 2))
    assert collector.update(history, payload) == {
        "2023-01-01": 20,
        "2025-02-01": 3,
        "2025-02-03": 2,
    }
    saved = history.read_bytes()
    assert json.loads(saved) == collector.update(history, payload)
    assert history.read_bytes() == saved


@pytest.mark.parametrize(
    "payload",
    [
        response(("bad-date", 2)),
        response(("2025-02-01", -2)),
        response(("2025-02-01", True)),
        response(("2025-02-01", 1), ("2025-02-01", 2)),
        {"package": "appendzip", "data": [{"category": "with_mirrors"}]},
    ],
)
def test_invalid_response_leaves_history_unchanged(tmp_path, payload):
    history = tmp_path / "history.json"
    history.write_bytes(b'{"2023-01-01": 20}')
    with pytest.raises(ValueError):
        collector.update(history, payload)
    assert history.read_bytes() == b'{"2023-01-01": 20}'
