import copy
import math

import pytest

from src.f1_data import add_course, add_student
from src.f2_enrollment import enroll
from src.f8_search import search_backtrack

SID = "115590001"


def put_student(state, credit_limit=24):
    result = add_student(state, {
        "student_id": SID, "name": "張測試",
        "department": "資工三甲", "credit_limit": credit_limit,
    })
    assert result["ok"], result["errors"]


def put_course(state, course_id, slots, credits=3, room_id="R101"):
    result = add_course(state, {
        "course_id": course_id, "name": "課" + course_id, "credits": credits,
        "category": "elective", "teacher": "王大明", "capacity": 30,
        "room_id": room_id, "slots": slots,
    })
    assert result["ok"], result["errors"]


def slot(day, period):
    return [{"day": day, "period": period}]


def solution_sets(result):
    return {frozenset(s["course_ids"]) for s in result["data"]["solutions"]}


def put_three_free(state):
    """三門互不衝堂、各 3 學分的課。"""
    put_course(state, "1150001", slot(1, "2"))
    put_course(state, "1150002", slot(2, "2"))
    put_course(state, "1150003", slot(3, "2"))


# ----------------------------------------------------------------------
# 正常案例（Normal）
# ----------------------------------------------------------------------

@pytest.mark.normal
def test_backtrack_all_subsets_when_no_constraint(state):
    """三門互不衝堂、沒有學分限制時，回傳全部 8 種組合。"""
    put_student(state)
    put_three_free(state)

    result = search_backtrack(state, {"student_id": SID})

    assert result["ok"] is True
    assert result["errors"] == []
    assert len(result["data"]["solutions"]) == 8
    assert frozenset({"1150001", "1150002", "1150003"}) in solution_sets(result)
    assert frozenset() in solution_sets(result)


@pytest.mark.normal
def test_backtrack_output_format_and_order(state):
    """每組解的課號已排序，解依 course_ids 字典序排序，並附 stats。"""
    put_student(state)
    put_three_free(state)

    data = search_backtrack(state, {"student_id": SID})["data"]

    assert data["student_id"] == SID
    course_lists = [s["course_ids"] for s in data["solutions"]]
    assert all(ids == sorted(ids) for ids in course_lists)
    assert course_lists == sorted(course_lists)
    assert data["solutions"][0] == {"course_ids": [], "total_credits": 0}
    assert data["stats"]["algorithm"] == "backtrack"
    assert data["stats"]["candidates"] == 3
    assert data["stats"]["nodes"] > 0
    assert data["stats"]["elapsed"] >= 0


@pytest.mark.normal
def test_backtrack_conflicting_courses_never_together(state):
    """同時段的兩門課不會同時出現在同一組解。"""
    put_student(state)
    put_course(state, "1150001", slot(1, "2"))
    put_course(state, "1150002", slot(1, "2"), room_id="R102")
    put_course(state, "1150003", slot(3, "2"))

    sets = solution_sets(search_backtrack(state, {"student_id": SID}))

    assert len(sets) == 6
    assert all(not {"1150001", "1150002"} <= s for s in sets)


@pytest.mark.normal
def test_backtrack_required_course_in_every_solution(state):
    """必修課出現在每一組解中。"""
    put_student(state)
    put_three_free(state)

    sets = solution_sets(search_backtrack(
        state, {"student_id": SID, "required_courses": ["1150002"]}))

    assert len(sets) == 4
    assert all("1150002" in s for s in sets)


@pytest.mark.normal
def test_backtrack_credit_range(state):
    """學分超過上限或低於下限的組合不出現。"""
    put_student(state)
    put_three_free(state)

    sets = solution_sets(search_backtrack(
        state, {"student_id": SID, "min_credits": 6, "max_credits": 6}))

    assert sets == {
        frozenset({"1150001", "1150002"}),
        frozenset({"1150001", "1150003"}),
        frozenset({"1150002", "1150003"}),
    }


@pytest.mark.normal
def test_backtrack_counts_enrolled_credits(state):
    """已選有效課程學分計入 total_credits，已選的課不再當候選。"""
    put_student(state)
    put_three_free(state)
    assert enroll(state, SID, "1150001")["ok"]

    data = search_backtrack(state, {"student_id": SID, "min_credits": 6})["data"]

    assert data["stats"]["candidates"] == 2
    assert {"course_ids": ["1150002"], "total_credits": 6} in data["solutions"]
    assert all(s["total_credits"] >= 6 for s in data["solutions"])


@pytest.mark.normal
def test_backtrack_respects_student_credit_limit(state):
    """學生本身 credit_limit 也是上限（由 F2 檢查）。"""
    put_student(state, credit_limit=6)
    put_three_free(state)

    sets = solution_sets(search_backtrack(state, {"student_id": SID}))

    assert len(sets) == 7
    assert all(len(s) <= 2 for s in sets)


# ----------------------------------------------------------------------
# 邊界案例（Boundary）
# ----------------------------------------------------------------------

@pytest.mark.boundary
def test_backtrack_no_candidates_returns_empty_schedule(state):
    """沒有候選課程時，只回傳「不再加選」一組解。"""
    put_student(state)

    data = search_backtrack(state, {"student_id": SID})["data"]

    assert data["solutions"] == [{"course_ids": [], "total_credits": 0}]
    assert data["stats"]["candidates"] == 0


@pytest.mark.boundary
def test_backtrack_credit_exactly_at_bounds(state):
    """總學分剛好等於上限、剛好等於下限都算可行。"""
    put_student(state)
    put_course(state, "1150001", slot(1, "2"), credits=2)
    put_course(state, "1150002", slot(2, "2"), credits=3)

    sets = solution_sets(search_backtrack(
        state, {"student_id": SID, "min_credits": 2, "max_credits": 5}))

    assert sets == {
        frozenset({"1150001"}),
        frozenset({"1150002"}),
        frozenset({"1150001", "1150002"}),
    }


@pytest.mark.boundary
def test_backtrack_all_pairwise_conflict(state):
    """所有候選兩兩衝堂時，解只有空集合與各單門課。"""
    put_student(state)
    put_course(state, "1150001", slot(1, "2"), room_id="R101")
    put_course(state, "1150002", slot(1, "2"), room_id="R102")

    sets = solution_sets(search_backtrack(state, {"student_id": SID}))

    assert sets == {frozenset(), frozenset({"1150001"}), frozenset({"1150002"})}


@pytest.mark.boundary
def test_backtrack_does_not_modify_inputs(state):
    """不修改 state 與 criteria。"""
    put_student(state)
    put_three_free(state)
    criteria = {"student_id": SID, "required_courses": ["1150001"], "min_credits": 3}
    state_before = copy.deepcopy(state)
    criteria_before = copy.deepcopy(criteria)

    search_backtrack(state, criteria)

    assert state == state_before
    assert criteria == criteria_before


@pytest.mark.boundary
def test_backtrack_time_limit_none_means_no_limit(state):
    """time_limit=None 不設上限，正常回傳。"""
    put_student(state)
    put_three_free(state)

    result = search_backtrack(state, {"student_id": SID}, time_limit=None)

    assert result["ok"] is True
    assert len(result["data"]["solutions"]) == 8


@pytest.mark.boundary
def test_backtrack_prunes_compared_with_full_tree(state):
    """學分上限擋住時回溯會剪枝，展開節點數少於完整二元樹 2^(n+1)-1。"""
    put_student(state, credit_limit=6)
    for day in range(1, 7):
        put_course(state, "115000" + str(day), slot(day, "2"))

    data = search_backtrack(state, {"student_id": SID})["data"]

    assert len(data["solutions"]) == 1 + 6 + 15
    assert data["stats"]["nodes"] < 2 ** 7 - 1


# ----------------------------------------------------------------------
# 錯誤案例（Error）
# ----------------------------------------------------------------------

@pytest.mark.error
def test_backtrack_invalid_criteria_returns_f5_errors(state):
    """criteria 不合法時沿用 F5 的錯誤，data 為 None。"""
    put_student(state)

    result = search_backtrack(state, {"student_id": "999999999"})

    assert result["ok"] is False
    assert result["data"] is None
    assert result["errors"][0]["code"] == "NOT_FOUND"


@pytest.mark.error
def test_backtrack_contradiction_returns_f5_errors(state):
    """min_credits > max_credits 回報 F5 的 CONSTRAINT_CONTRADICTION。"""
    put_student(state)
    put_three_free(state)

    result = search_backtrack(state, {"student_id": SID, "min_credits": 9, "max_credits": 3})

    assert result["ok"] is False
    assert result["data"] is None
    assert "CONSTRAINT_CONTRADICTION" in {e["code"] for e in result["errors"]}


@pytest.mark.error
@pytest.mark.parametrize("bad", [-1, True, "10", math.inf, math.nan, [5]])
def test_backtrack_invalid_time_limit(state, bad):
    """time_limit 不是非負有限數值時回報 INVALID_FIELD。"""
    put_student(state)

    result = search_backtrack(state, {"student_id": SID}, time_limit=bad)

    assert result["ok"] is False
    assert result["data"] is None
    assert result["errors"][0]["code"] == "INVALID_FIELD"
    assert result["errors"][0]["detail"] == {"field": "time_limit"}


@pytest.mark.error
def test_backtrack_time_limit_zero_exceeded(state):
    """time_limit=0 立即逾時，回報 TIME_LIMIT_EXCEEDED 且不拋例外。"""
    put_student(state)
    put_three_free(state)

    result = search_backtrack(state, {"student_id": SID}, time_limit=0)

    assert result["ok"] is False
    assert result["data"] is None
    error = result["errors"][0]
    assert error["code"] == "TIME_LIMIT_EXCEEDED"
    assert error["detail"]["algorithm"] == "backtrack"
    assert error["detail"]["time_limit"] == 0
