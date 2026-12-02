from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from hypothesis import given, settings
from hypothesis import strategies as st
from hypothesis.stateful import RuleBasedStateMachine, invariant, rule

from appendzip.appendzip import appendzip

NAMES = st.sampled_from(["a", "b", "a/nested", "מסמכים/שלום", "雪/😀", "c/file.bin"])
PAYLOADS = st.binary(max_size=8192)


def contents(archive):
    with ZipFile(archive) as result:
        names = result.namelist()
        assert len(names) == len(set(names))
        return {name: result.read(name) for name in names}


# Archive rewrites sync to disk, so runner I/O latency can vary between examples.
@settings(deadline=None)
@given(initial=st.dictionaries(NAMES, PAYLOADS), name=NAMES, payload=PAYLOADS)
def test_round_trip_and_logical_idempotence(initial, name, payload):
    with TemporaryDirectory() as directory:
        archive, source = Path(directory) / "archive.zip", Path(directory) / "source"
        with ZipFile(archive, "w") as result:
            for existing, data in initial.items():
                result.writestr(existing, data)
        source.write_bytes(payload)
        expected = initial | {name: payload}
        appendzip(archive, source, name)
        assert contents(archive) == expected
        appendzip(archive, source, name)
        assert contents(archive) == expected


class ArchiveOperations(RuleBasedStateMachine):
    def __init__(self):
        super().__init__()
        self.directory = TemporaryDirectory()
        path = Path(self.directory.name)
        self.archive, self.source = path / "archive.zip", path / "source"
        with ZipFile(self.archive, "w"):
            pass
        self.expected: dict[str, bytes] = {}

    @rule(name=NAMES, payload=PAYLOADS)
    def put(self, name, payload):
        self.source.write_bytes(payload)
        appendzip(self.archive, self.source, name)
        self.expected[name] = payload

    @invariant()
    def matches_reference(self):
        assert contents(self.archive) == self.expected

    def teardown(self):
        self.directory.cleanup()


TestArchiveOperations = ArchiveOperations.TestCase
TestArchiveOperations.settings = settings(stateful_step_count=30, deadline=None)
