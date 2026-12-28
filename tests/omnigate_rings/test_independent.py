# Adapted for the standalone openXfoundry package. See provenance.json.
from openxfoundry.compare import NODE, independent
from openxfoundry.corpus import collect


def test_independent_consumer():
    src = NODE.read_text()
    assert (
        "node:child_process" not in src
        and ".expected.json" not in src
        and "readFileSync(" not in src
    )
    for data, expected in collect():
        assert independent(data) == dict(expected, kind="report"), (
            data["case"],
            data["variant"],
        )
