# Adapted for the standalone openXfoundry package. See provenance.json.
import pytest

from openxfoundry.loader import Invalid, check

from .fixtures import event


def test_strict_request():
    r = event("discover")["request"]
    check("request", r)
    for edits in [
        {"schema_version": "1"},
        {"extra": 1},
        {"expected_revision": True},
        {"expected_revision": 2**53},
        {"operation": "execute"},
        {"payload": {"token": "x"}},
        {"kind": "decision"},
    ]:
        with pytest.raises(Invalid):
            check("request", dict(r, **edits))
