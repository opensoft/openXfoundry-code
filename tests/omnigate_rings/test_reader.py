# Adapted for the standalone openXfoundry package. See provenance.json.
from openxfoundry.corpus import collect
from openxfoundry.reader import run


def test_reference_answers():
    for data, expected in collect():
        assert run(data) == dict(expected, kind="report"), (
            data["case"],
            data["variant"],
        )
