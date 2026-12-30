"""Bugs found in review. Each test asks both readers and expects the same answer."""

import json

import pytest

from openxfoundry import compare
from openxfoundry.corpus import collect
from openxfoundry.loader import Invalid
from openxfoundry.reader import run
from openxfoundry.state import record

from .fixtures import NOW, event, offer, world

LATER = "2026-01-01T12:01:00Z"
READY = {"approved": True, "confirmed": True, "affiliated": True, "runtime": 1}


def replay(events, initial=None):
    data = record(
        "input",
        case="review",
        variant="regression",
        initial=initial or world(),
        events=events,
    )
    report = run(data)
    assert compare.independent(data) == report
    return report["steps"]


def reasons(steps):
    return [step["decision"]["reason"] for step in steps]


@pytest.mark.parametrize(
    "fact, refusal", [("affiliated", "authority_revoked"), ("online", "unavailable")]
)
def test_a_repeated_request_still_reports_lost_authority(fact, refusal):
    first, repeated, delivery = replay(
        [offer("reserve"), offer("reserve", **{fact: False}), offer("deliver", seq=2)]
    )
    assert repeated["replayed"] and repeated["decision"] == first["decision"]
    assert repeated["device"] == first["device"]
    assert delivery["decision"]["reason"] == refusal
    assert delivery["bytes_released"] == 0


@pytest.mark.parametrize("fact", ["affiliated", "online"])
def test_an_outdated_or_changed_repeat_reports_nothing(fact):
    early = offer("reserve", **{fact: False})
    changed = offer("reserve", job="j2", **{fact: False})
    late = offer("dispatch", seq=2, job="j3", at=LATER)
    delivery = offer("deliver", seq=3, at=LATER)
    assert reasons(replay([offer("reserve"), late, early, delivery]))[-1] == "delivered"
    assert reasons(replay([offer("reserve"), changed, offer("deliver", seq=3)])) == [
        "reserved",
        "request_conflict",
        "delivered",
    ]


def test_a_repeated_qualification_stays_valid():
    data = next(d for d, x in collect() if "qualified" in reasons(x["steps"]))
    test = next(e for e in data["events"] if e["request"]["operation"] == "qualify")
    data["events"] = [test, test]
    report = run(data)
    assert compare.independent(data) == report
    assert reasons(report["steps"]) == ["qualified", "qualified"]
    ring, profile = (test["request"]["scope"][k] for k in ("ring", "profile"))
    from openxfoundry.decisions import Engine

    engine = Engine(data["initial"])
    for item in data["events"]:
        engine.apply(item)
    device = engine.state["devices"][test["request"]["scope"]["device"]]
    assert profile in device["qualified"][ring]


@pytest.mark.parametrize("online", [True, False])
@pytest.mark.parametrize("job", ["j1", "host"])
def test_every_attempt_needs_its_own_cleanup(job, online):
    events = [
        offer("reserve", job=job),
        offer("deliver", seq=2, job=job, online=online),
        event("stop", seq=3, job=job),
        event("reconcile", seq=4, rev=2, job=job, facts={"online": True, "confirmed": True}),
        event("resume", seq=5, rev=2, job=job, facts=READY),
        event("terminate", seq=6, rev=2, job=job, facts={"terminated": True}),
        event("reclaim", seq=7, rev=2, job=job, facts={"reclaimed": True}),
        event("reconcile", seq=8, rev=2, job=job, facts={"online": True, "confirmed": True}),
        event("resume", seq=9, rev=2, job=job, facts=READY),
    ]
    steps = replay(events)
    assert reasons(steps) == [
        "reserved",
        "delivered" if online else "unavailable",
        "stopped",
        "cleanup_pending",
        "authority_revoked",
        "terminated",
        "reclaimed",
        "reconciled",
        "resumed",
    ]
    assert job in steps[3]["pending"]
    assert steps[6]["pending"] == ([] if online else ["host"])
    assert steps[7]["pending"] == []


@pytest.mark.parametrize("name", ["constructor", "toString", "valueOf", "hasOwnProperty"])
@pytest.mark.parametrize("old", ["j1", "a", "pc1", "linux"])
def test_names_that_javascript_also_uses(old, name):
    def rename(value):
        text = json.dumps(value)
        for before, after in (
            (f'"{old}"', f'"{name}"'),
            (f'"result-{old}"', f'"result-{name}"'),
        ):
            text = text.replace(before, after)
        return json.loads(text)

    wanted = {("R12", "transfer"), ("C08", "stop"), ("P05", "permit"), ("C10", "permit")}
    found = 0
    for data, _ in collect():
        if (data["case"], data["variant"]) in wanted:
            found += 1
            renamed = rename(data)
            report = run(renamed)
            assert compare.independent(renamed) == report
            assert reasons(report["steps"]) == reasons(run(data)["steps"])
    assert found == len(wanted)


def test_the_second_reader_refuses_a_malformed_input(monkeypatch):
    data = record(
        "input", case="review", variant="regression", initial=world(), events=[event("withdraw")]
    )
    assert reasons(compare.independent(data)["steps"]) == ["withdrawn"]
    data["events"][0]["request"]["payload"]["terms"] = 1
    monkeypatch.setattr(compare.subprocess, "run", lambda *_a, **_k: pytest.fail("ran Node.js"))
    for reader in (run, compare.independent):
        with pytest.raises(Invalid):
            reader(data)
