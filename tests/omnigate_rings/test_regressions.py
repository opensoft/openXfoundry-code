"""Bugs found in review. Each test asks both readers and expects the same answer."""

import json

import pytest

from openxfoundry import compare
from openxfoundry.corpus import collect
from openxfoundry.decisions import Engine
from openxfoundry.loader import Invalid
from openxfoundry.reader import run
from openxfoundry.state import record

from .fixtures import END, attempt, edit, event, offer, reservation, world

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


def incomplete():
    """Requests that lack a field they need, or that name a ring that does not exist."""
    join = {"facts": {"affiliated": True}, "terms": 1}
    yield "verify without a subject", event("verify", facts={"proof": True}), {}
    yield "link without a subject", event("link", facts={"both": True}), {}
    yield "choice without a route", event("choose_route", facts=ROUTE), {"state": "eligible"}
    yield "provision without a ring", event("provision"), {}
    yield "invite without an invitation", event("invite", invite="i1"), {}
    yield "invite without a number", event("invite", invitation=INVITATION), {}
    yield "reserve without an attempt", without(offer("reserve"), "attempt"), {}
    yield "deliver without an attempt", without(offer("deliver"), "attempt"), {}
    yield "dispatch without an attempt", without(offer("dispatch"), "attempt"), {}
    yield "result without an attempt", without(offer("accept_result"), "attempt"), {}
    yield "join an unknown ring", event("join", "nowhere", **join), {}
    yield "accept for an unknown ring", event("accept", "nowhere", invite="i1", **join), {}
    yield "renew for a removed ring", event("renew", facts={"affiliated": True}), {"gone": "a"}
    yield "plan with a removed ring", edit(), {"gone": "a"}


INVITATION = record(
    "invitation",
    issuer="steward-a",
    recipient="person",
    ring="a",
    expires=END,
    used=False,
    revoked=False,
)
ROUTE = {"eligible": True, "policy": True, "credential": False, "managed": False}


def without(item, field):
    del item["request"]["payload"][field]
    return item


@pytest.mark.parametrize("name, item, change", [pytest.param(*c, id=c[0]) for c in incomplete()])
def test_an_incomplete_request_is_malformed(name, item, change):
    initial = world()
    initial["rings"].pop(change.get("gone"), None)
    initial["devices"]["pc1"]["state"] = change.get("state", "ready")
    step = replay([item], initial)[0]
    assert step["decision"]["outcome"] == "deny"
    assert step["decision"]["reason"] == "malformed"


def test_both_readers_agree_when_any_field_is_missing():
    """Take one accepted request of each kind and leave out each field once."""
    tried = {}
    for data, expected in collect():
        for n, (item, step) in enumerate(zip(data["events"], expected["steps"])):
            op = item["request"]["operation"]
            if op in tried or step["decision"]["outcome"] != "allow":
                continue
            tried[op] = 0
            for path in (["facts"], ["request", "payload"]):
                fields = item
                for key in path:
                    fields = fields[key]
                for field in list(fields):
                    value = fields.pop(field)
                    assert compare.independent(data) == run(data), (op, field)
                    fields[field] = value
                    tried[op] += 1
    assert len(tried) >= 25 and sum(tried.values()) >= 100


def member_with(status, ring):
    """A person with this status who also has an unused invitation to a private ring."""
    initial = world()
    initial["memberships"][ring]["status"] = status
    if initial["rings"][ring]["mode"] == "private":
        initial["invites"]["i1"] = dict(INVITATION)
    return initial


def back(ring, seq, rev=2):
    """The person asks to come back, with the invitation where one is needed."""
    invite = {"invite": "i1"} if ring == "a" else {}
    return event("accept" if invite else "join", ring, seq=seq, rev=rev, terms=1, **invite)


def state_after(events, initial):
    engine = Engine(initial)
    for item in events:
        engine.apply(item)
    return engine.state


@pytest.mark.parametrize("ring", ["a", "x", "z"])
def test_a_suspended_person_cannot_leave_and_come_back(ring):
    events = [
        event("suspend", ring),
        event("leave", ring, seq=2, rev=2),
        back(ring, seq=3),
        edit([(ring, "100", 1)], seq=4, rev=2),
        offer("reserve", ring, seq=5, rev=2),
    ]
    initial = member_with("active", ring)
    steps = replay(events, initial)
    assert reasons(steps)[:3] == ["suspended", "left", "authority_revoked"]
    assert [s["decision"]["outcome"] for s in steps[2:]] == ["deny"] * 3
    assert state_after(events, initial)["memberships"][ring]["status"] == "suspended"


@pytest.mark.parametrize("ring", ["a", "x", "z"])
@pytest.mark.parametrize("status", ["denied", "suspended"])
def test_leaving_keeps_the_status_but_still_ends_the_work(status, ring):
    initial = member_with(status, ring)
    initial["reservations"]["j1"] = reservation(attempt(ring))
    events = [event("leave", ring), back(ring, seq=2)]
    steps = replay(events, initial)
    assert reasons(steps) == ["left", "authority_revoked"]
    assert steps[0]["pending"] == ["j1"]
    after = state_after(events, initial)
    assert after["memberships"][ring]["status"] == status
    assert ring in initial["devices"]["pc1"]["selected"]
    assert ring not in after["devices"]["pc1"]["selected"]
    assert after["reservations"]["j1"]["cancelled"]


def test_leaving_does_not_hide_a_lost_affiliation():
    events = [
        offer("reserve", "x"),
        offer("deliver", "x", seq=2, affiliated=False),
        event("leave", "x", seq=3),
        back("x", seq=4),
    ]
    assert reasons(replay(events)) == [
        "reserved",
        "authority_revoked",
        "left",
        "authority_revoked",
    ]


@pytest.mark.parametrize("status", ["active", "pending", "left"])
@pytest.mark.parametrize("ring", ["a", "x", "z"])
def test_anyone_else_can_leave_and_come_back(status, ring):
    answer = "approval_pending" if ring == "z" else "joined"
    initial = member_with(status, ring)
    leave = event("leave", ring)
    assert reasons(replay([leave, back(ring, seq=2)], initial)) == ["left", answer]
    assert state_after([leave], initial)["memberships"][ring]["status"] == "left"
