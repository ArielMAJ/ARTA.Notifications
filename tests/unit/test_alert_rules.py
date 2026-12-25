from datetime import datetime

import pytest
from pydantic import ValidationError

from src.schemas.alert_schema import SignupRules, SpikeRules
from src.services.alerts.signups import split
from src.services.alerts.spikes import find, last_window
from src.services.alerts.vercel import Use


def test_one_by_one_then_in_batches_then_nothing():
    emails = split(list(range(1, 201)), SignupRules())
    sizes = [len(one) for one in emails]
    assert sizes == [1] * 20 + [10] * 8 + [25] * 4
    assert [n for one in emails for n in one] == list(range(1, 201))


@pytest.mark.parametrize(("last", "waits"), [(20, 0), (21, 1), (29, 9), (30, 0)])
def test_a_batch_waits_until_it_is_full(last, waits):
    emails = split(list(range(20, last + 1)), SignupRules())
    assert last - 20 + 1 - sum(map(len, emails)) == waits


def test_the_last_ones_dont_wait_for_a_batch_that_never_comes():
    chosen = SignupRules(each_until=0, batch=10, batch_until=15, stop_at=15)
    assert split(list(range(1, 16)), chosen) == [
        list(range(1, 11)),
        list(range(11, 16)),
    ]


def test_smaller_batches_apply_to_the_ones_that_were_waiting():
    chosen = SignupRules(batch=5)
    assert split(list(range(21, 29)), chosen) == [list(range(21, 26))]


@pytest.mark.parametrize(
    "wrong",
    [{"each_until": 150}, {"batch_until": 300}, {"batch": 0}, {"stop_at": -1}],
)
def test_wrong_rules(wrong):
    with pytest.raises(ValidationError):
        SignupRules(**wrong)


@pytest.mark.parametrize(
    ("now", "began"),
    [("10:03", "09:45"), ("10:16", "09:45"), ("10:18", "10:00"), ("00:03", "23:45")],
)
def test_only_minutes_that_are_complete(now, began):
    moment = datetime.fromisoformat(f"2026-12-25T{now}:30")
    assert f"{last_window(moment):%H:%M}" == began


def kinds(uses, usual, **chosen):
    return [(s.kind, s.project) for s in find(uses, usual, SpikeRules(**chosen))]


def test_traffic_is_compared_with_the_usual():
    uses = [Use("a", 500, 0), Use("b", 500, 0), Use("c", 299, 0)]
    # `c` is much more than its usual, but still little
    assert kinds(uses, {"a": 100, "b": 101, "c": 1}) == [("traffic", "a")]


def test_traffic_waits_to_know_what_is_usual_and_errors_dont():
    uses = [Use("new", 9000, 900)]
    assert kinds(uses, None) == [("errors", "new")]
    assert kinds(uses, {}) == [("traffic", "new"), ("errors", "new")]


def test_errors_need_the_number_and_the_share():
    uses = [Use("few", 9, 9), Use("rare", 10_000, 100), Use("bad", 200, 10)]
    assert kinds(uses, None) == [("errors", "bad")]


def test_each_one_can_be_off():
    uses = [Use("a", 9000, 900)]
    assert kinds(uses, {}, traffic=False) == [("errors", "a")]
    assert kinds(uses, {}, errors=False) == [("traffic", "a")]
