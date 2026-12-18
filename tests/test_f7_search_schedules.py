"""F7 search_schedules 測試：串接 F8 搜尋結果並以 score_schedule 排序。"""

import pytest

from src.common.state import State
from src.f1_data import add_course, add_room, add_student
from src.f7_search import search_schedules

STUDENT_ID = "115590001"
C1, C2, C3 = "1150001", "1150002", "1150003"


def _make_state():
    state = State()
    for rid, bldg in (("R101", "一教"), ("R102", "二教")):
        assert add_room(state, {"room_id": rid, "building": bldg, "capacity": 50})["ok"]
    assert add_student(state, {
        "student_id": STUDENT_ID, "name": "王小明", "department": "資工", "credit_limit": 12,
    })["ok"]
    return state


def _add(state, cid, credits, day, period, room_id="R101"):
    res = add_course(state, {
        "course_id": cid, "name": f"課程{cid}", "credits": credits, "category": "elective",
        "teacher": "教師", "capacity": 30, "room_id": room_id,
        "slots": [{"day": day, "period": period}],
    })
    assert res["ok"], res["errors"]


@pytest.mark.normal
@pytest.mark.parametrize("algorithm", ["backtrack", "brute_force"])
def test_search_schedules_ranks_by_score_descending(algorithm):
    state = _make_state()
    _add(state, C1, 3, 2, "2", "R101")  # 偏好星期二，希望課程
    _add(state, C2, 3, 1, "1", "R102")  # 早八、非偏好日
    criteria = {
        "student_id": STUDENT_ID,
        "wanted_courses": [C1],
        "preferred_days": [2],
        "min_credits": 3,
        "max_credits": 3,
    }
    res = search_schedules(state, criteria, algorithm=algorithm)
    assert res["ok"] is True
    assert res["data"]["student_id"] == STUDENT_ID
    schedules = res["data"]["schedules"]
    assert len(schedules) == 2
    assert schedules[0]["course_ids"] == [C1]
    assert schedules[1]["course_ids"] == [C2]
    assert schedules[0]["total_score"] >= schedules[1]["total_score"]
    assert "breakdown" in schedules[0]


@pytest.mark.normal
def test_search_schedules_same_results_for_both_algorithms():
    state = _make_state()
    _add(state, C1, 2, 2, "2", "R101")
    _add(state, C2, 2, 2, "3", "R101")
    _add(state, C3, 2, 4, "2", "R102")
    criteria = {"student_id": STUDENT_ID, "preferred_days": [2, 4], "min_credits": 2, "max_credits": 4}
    r_back = search_schedules(state, criteria, algorithm="backtrack")
    r_brute = search_schedules(state, criteria, algorithm="brute_force")
    assert r_back["ok"] is True and r_brute["ok"] is True
    assert r_back["data"]["schedules"] == r_brute["data"]["schedules"]


@pytest.mark.boundary
def test_search_schedules_no_feasible_returns_error():
    state = _make_state()
    _add(state, C1, 2, 1, "1", "R101")
    _add(state, C2, 2, 1, "1", "R102")  # 衝堂湊不到 4 學分
    res = search_schedules(state, {"student_id": STUDENT_ID, "min_credits": 4, "max_credits": 6})
    assert res["ok"] is False
    assert res["data"] is None
    assert res["errors"][0]["code"] == "NO_FEASIBLE_SCHEDULE"


@pytest.mark.error
def test_search_schedules_invalid_algorithm():
    state = _make_state()
    res = search_schedules(state, {"student_id": STUDENT_ID}, algorithm="unknown")
    assert res["ok"] is False
    assert res["data"] is None
    assert res["errors"][0]["code"] == "INVALID_FIELD"
    assert res["errors"][0]["detail"] == {"field": "algorithm"}

@pytest.mark.boundary
def test_search_schedules_time_limit_exceeded():
    state = _make_state()
    _add(state, C1, 3, 2, "2", "R101")
    res = search_schedules(state, {"student_id": STUDENT_ID}, time_limit=0)
    assert res["ok"] is False
    assert res["data"] is None
    assert res["errors"][0]["code"] == "TIME_LIMIT_EXCEEDED"


@pytest.mark.error
def test_search_schedules_invalid_criteria_returns_f5_error():
    state = _make_state()
    res = search_schedules(state, {"student_id": "999999999"})
    assert res["ok"] is False
    assert res["data"] is None
    assert res["errors"][0]["code"] == "NOT_FOUND"


@pytest.mark.normal
def test_search_schedules_tie_breaks_by_course_ids():
    state = _make_state()
    _add(state, C2, 3, 2, "2", "R101")  # 先加入 C2，確認排序非依加入順序
    _add(state, C1, 3, 2, "3", "R101")
    criteria = {"student_id": STUDENT_ID, "min_credits": 3, "max_credits": 3}
    res = search_schedules(state, criteria)
    assert res["ok"] is True
    schedules = res["data"]["schedules"]
    assert len(schedules) == 2
    assert schedules[0]["total_score"] == schedules[1]["total_score"]
    assert [s["course_ids"] for s in schedules] == [[C1], [C2]]
    