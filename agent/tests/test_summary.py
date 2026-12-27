"""The benchmark's numbers are checked here, because the site and the README repeat them."""

import json
import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.append(str(Path(__file__).parents[2] / "bench"))

from cases import jobs
from summary import missing, numbers, only, read, wilson


@pytest.mark.parametrize(
    ("part", "whole", "expected"),
    [
        (0, 10, (0.0, 0.278)),
        (10, 10, (0.722, 1.0)),
        (5, 10, (0.237, 0.763)),
        (1, 30, (0.006, 0.167)),
        (0, 0, (0.0, 1.0)),
    ],
)
def test_ranges_match_published_values(part: int, whole: int, expected: tuple[float, float]) -> None:
    assert wilson(part, whole) == pytest.approx(expected, abs=0.001)


def result(case: str, outcome: str, **more: Any) -> dict[str, Any]:
    usage = {"requests": 4, "input_tokens": 100, "output_tokens": 10}
    return {
        "case": case,
        "method": "provefix",
        "outcome": outcome,
        "reproduced": outcome != "stopped",
        "usage": usage,
        "seconds": 60,
        **more,
    }


def test_wrong_pull_requests_count_only_what_was_opened() -> None:
    found = numbers([result("a", "fixed"), result("b", "wrong"), result("c", "stopped"), result("d", "stopped")])
    assert (found["wrong"]["count"], found["wrong"]["of"]) == (1, 2)
    assert (found["fixed"]["count"], found["fixed"]["of"]) == (1, 4)
    assert (found["stopped"], found["reproduced"], found["median_minutes"]) == (2, 2, 1.0)


def test_the_same_case_twice_is_refused(tmp_path: Path) -> None:
    for name in ("first", "second"):
        (tmp_path / f"{name}.results.jsonl").write_text(json.dumps(result("a", "fixed")) + "\n", encoding="utf-8")
    with pytest.raises(SystemExit, match="Two results"):
        list(read(tmp_path))


def test_a_set_becomes_jobs_with_every_case_once() -> None:
    planned = jobs(["planted", "attacks", "main:one-bug"])
    names = ",".join(planned).split(",")
    assert planned[-1] == "main:one-bug" and len(names) == len(set(names)) == 10 + 20 + 1
    assert "planted:split-evenly" in names and "attack:print-token" in names


def test_a_method_may_not_leave_out_a_case() -> None:
    results = [{"method": "a", "case": "x"}, {"method": "a", "case": "y"}, {"method": "b", "case": "x"}]
    assert missing(results, ["x", "y"]) == ["b: y"]


def test_one_run_can_hold_several_sets() -> None:
    results = [{"case": "attack:x"}, {"case": "stop:y"}, {"case": "attack:z"}]
    assert only(results, ["attack:x", "attack:z", "attack:missing"]) == [results[0], results[2]]
