"""F8 窮舉搜尋測試：正常、邊界、錯誤與解集合比對。"""

import copy

import pytest

from src.common.state import State
from src.f1_data import add_course, add_room, add_student
from src.f8_search import search_backtrack, search_brute_force

STUDENT_ID = "115590001"
C1, C2, C3, C4, E1 = "1150001", "1150002", "1150003", "1150004", "1150005"


def _make_state():
    """建立含 3 間教室、1 名學生的基本 State。"""
    state = State()
    for rid, bldg in (("R101", "一教"), ("R102", "二教"), ("R103", "三教")):
        res = add_room(state, {"room_id": rid, "building": bldg, "capacity": 50})
        assert res["ok"], res["errors"]
    res = add_student(state, {
        "student_id": STUDENT_ID, "name": "王小明", "department": "資工", "credit_limit": 12,
    })
    assert res["ok"], res["errors"]
    return state


def _add(state, cid, credits, day, period, room_id="R101", category="elective"):
    """快速新增測試課程。"""
    res = add_course(state, {
        "course_id": cid, "name": f"課程{cid}", "credits": credits, "category": category,
        "teacher": "教師", "capacity": 30, "room_id": room_id,
        "slots": [{"day": day, "period": period}],
    })
    assert res["ok"], res["errors"]


def _solution_set(result):
    """轉成課程代號集合的集合，用來比對兩種解法解集合是否相同。"""
    return {frozenset(s["course_ids"]) for s in result["data"]["solutions"]}


# ---------------------------------------------------------------- normal

@pytest.mark.normal
def test_brute_force_finds_all_subsets_and_stats():
    state = _make_state()
    _add(state, C1, 2, 1, "1", "R101")
    _add(state, C2, 3, 2, "1", "R102")
    _add(state, C3, 1, 3, "1", "R103")
    res = search_brute_force(state, {"student_id": STUDENT_ID, "min_credits": 0, "max_credits": 12})
    assert res["ok"] is True
    assert len(res["data"]["solutions"]) == 8
    assert res["data"]["student_id"] == STUDENT_ID
    stats = res["data"]["stats"]
    assert stats["algorithm"] == "brute_force"
    assert stats["candidates"] == 3
    assert stats["nodes"] == 8  # 窮舉列舉全部 2^3 個子集合
    assert stats["elapsed"] >= 0


@pytest.mark.normal
def test_brute_force_matches_backtrack_with_conflicts_and_required():
    state = _make_state()
    _add(state, C1, 3, 1, "1", "R101")  # 與 C2 衝堂
    _add(state, C2, 3, 1, "1", "R102")
    _add(state, C3, 2, 2, "2", "R101")
    _add(state, C4, 2, 3, "3", "R101")
    criteria = {
        "student_id": STUDENT_ID,
        "required_courses": [C3],
        "min_credits": 4,
        "max_credits": 6,
    }
    brute = search_brute_force(state, criteria)
    back = search_backtrack(state, criteria)
    assert brute["ok"] is True and back["ok"] is True
    assert _solution_set(brute) == _solution_set(back)
    assert all(C3 in s["course_ids"] for s in brute["data"]["solutions"])


@pytest.mark.normal
def test_brute_force_counts_existing_enrollments():
    state = _make_state()
    _add(state, E1, 3, 1, "1", "R101")
    _add(state, C1, 2, 2, "1", "R102")
    _add(state, C2, 3, 3, "1", "R103")
    state.enrollments.add((STUDENT_ID, E1))
    criteria = {"student_id": STUDENT_ID, "min_credits": 5, "max_credits": 6}
    brute = search_brute_force(state, criteria)
    back = search_backtrack(state, criteria)
    assert brute["ok"] is True
    assert brute["data"]["solutions"] == back["data"]["solutions"]


# ---------------------------------------------------------------- boundary

@pytest.mark.boundary
def test_brute_force_empty_candidates_within_credits():
    state = _make_state()
    res = search_brute_force(state, {"student_id": STUDENT_ID, "min_credits": 0, "max_credits": 6})
    assert res["ok"] is True
    assert res["data"]["solutions"] == [{"course_ids": [], "total_credits": 0}]
    assert res["data"]["stats"]["nodes"] == 1


@pytest.mark.boundary
def test_brute_force_no_feasible_solution_returns_empty_list():
    state = _make_state()
    _add(state, C1, 2, 1, "1", "R101")
    _add(state, C2, 2, 1, "1", "R102")  # 與 C1 衝堂，湊不到 4 學分
    res = search_brute_force(state, {"student_id": STUDENT_ID, "min_credits": 4, "max_credits": 6})
    assert res["ok"] is True
    assert res["data"]["solutions"] == []


@pytest.mark.boundary
def test_brute_force_does_not_mutate_inputs():
    state = _make_state()
    _add(state, C1, 2, 1, "1", "R101")
    criteria = {"student_id": STUDENT_ID, "min_credits": 0, "max_credits": 6}
    snap_enrollments = set(state.enrollments)
    snap_criteria = copy.deepcopy(criteria)
    search_brute_force(state, criteria)
    assert state.enrollments == snap_enrollments
    assert criteria == snap_criteria


@pytest.mark.boundary
def test_brute_force_exact_credit_bounds_and_no_time_limit():
    state = _make_state()
    _add(state, C1, 3, 1, "1", "R101")
    _add(state, C2, 2, 2, "2", "R102")
    res = search_brute_force(
        state, {"student_id": STUDENT_ID, "min_credits": 5, "max_credits": 5}, time_limit=None,
    )
    assert res["ok"] is True
    assert res["data"]["solutions"] == [{"course_ids": [C1, C2], "total_credits": 5}]


# ---------------------------------------------------------------- error

@pytest.mark.error
def test_brute_force_invalid_student_returns_not_found():
    state = _make_state()
    res = search_brute_force(state, {"student_id": "115599999"})
    assert res["ok"] is False
    assert res["data"] is None
    assert res["errors"][0]["code"] == "NOT_FOUND"


@pytest.mark.error
@pytest.mark.parametrize("bad_limit", [-1, True, False, "10", float("inf"), float("nan")])
def test_brute_force_invalid_time_limit(bad_limit):
    state = _make_state()
    res = search_brute_force(state, {"student_id": STUDENT_ID}, time_limit=bad_limit)
    assert res["ok"] is False
    assert res["data"] is None
    assert any(e["code"] == "INVALID_FIELD" and e["detail"] == {"field": "time_limit"} for e in res["errors"])


@pytest.mark.error
def test_brute_force_time_limit_exceeded():
    state = _make_state()
    _add(state, C1, 2, 1, "1", "R101")
    res = search_brute_force(state, {"student_id": STUDENT_ID}, time_limit=0)
    assert res["ok"] is False
    assert res["data"] is None
    assert len(res["errors"]) == 1
    assert res["errors"][0]["code"] == "TIME_LIMIT_EXCEEDED"
    assert res["errors"][0]["detail"]["algorithm"] == "brute_force"
    assert res["errors"][0]["detail"]["time_limit"] == 0