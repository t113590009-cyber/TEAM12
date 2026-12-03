import copy
import pytest

from src.f1_data import add_course, add_student, cancel_course
from src.f2_enrollment import enroll
from src.f7_search import DEFAULT_WEIGHTS, score_schedule


def put_student(state, student_id="115590001", credit_limit=24):
    result = add_student(state, {
        "student_id": student_id, "name": "張測試",
        "department": "資工三甲", "credit_limit": credit_limit,
    })
    assert result["ok"], result["errors"]


def put_course(state, course_id, slots, room_id="R101", credits=3):
    result = add_course(state, {
        "course_id": course_id, "name": "課" + course_id, "credits": credits,
        "category": "elective", "teacher": "王大明", "capacity": 30,
        "room_id": room_id, "slots": slots,
    })
    assert result["ok"], result["errors"]


# ----------------------------------------------------------------------
# 正常案例（Normal）
# ----------------------------------------------------------------------

@pytest.mark.normal
def test_score_schedule_default_weights(state):
    """預設權重下，各項指標、breakdown 與 total_score 計算正確。"""
    put_student(state)
    put_course(state, "1150001", [{"day": 2, "period": "1"}, {"day": 2, "period": "3"}], room_id="R101")
    put_course(state, "1150002", [{"day": 4, "period": "2"}, {"day": 4, "period": "3"}], room_id="R102")
    put_course(state, "1150003", [{"day": 5, "period": "5"}], room_id="R101")
    criteria = {
        "student_id": "115590001",
        "wanted_courses": ["1150001", "1150003"],
        "preferred_days": [2],
    }

    result = score_schedule(state, "115590001", ["1150001", "1150002"], criteria)
    assert result["ok"] is True
    assert result["errors"] == []
    data = result["data"]
    assert data["metrics"] == {
        "wanted_count": 1,
        "wanted_total": 2,
        "preferred_slot_ratio": 0.5,
        "school_days_count": 2,
        "free_gaps_count": 1,
        "early_morning_count": 1,
        "adjacent_pairs_count": 1,
        "total_travel_minutes": 0.0,
    }
    assert data["breakdown"] == {
        "wanted_ratio": 15.0,
        "preferred_days": 7.5,
        "school_days": -20.0,
        "free_gaps": -5.0,
        "early_morning": -8.0,
        "compactness": 3.0,
        "travel_penalty": 0.0,
    }
    assert data["total_score"] == -7.5


@pytest.mark.normal
def test_score_schedule_custom_weights_changes_ranking(state):
    """調高 school_days 扣分權重時，兩份課表的推薦順序會反轉。"""
    put_student(state)
    # 課表 A：集中 2 天（週二、四），各 1 空堂、1 早八、1 連堂
    put_course(state, "1150001", [{"day": 2, "period": "1"}, {"day": 2, "period": "2"}, {"day": 2, "period": "4"}])
    put_course(state, "1150002", [{"day": 4, "period": "1"}, {"day": 4, "period": "2"}, {"day": 4, "period": "4"}])
    # 課表 B：分散 3 天（週一、三、五），0 空堂、0 早八、2 連堂
    put_course(state, "1150003", [{"day": 1, "period": "2"}, {"day": 1, "period": "3"}])
    put_course(state, "1150004", [{"day": 3, "period": "5"}, {"day": 3, "period": "6"}])
    put_course(state, "1150005", [{"day": 5, "period": "7"}])

    sched_a = ["1150001", "1150002"]
    sched_b = ["1150003", "1150004", "1150005"]
    criteria = {"student_id": "115590001"}

    score_a_default = score_schedule(state, "115590001", sched_a, criteria)["data"]["total_score"]
    score_b_default = score_schedule(state, "115590001", sched_b, criteria)["data"]["total_score"]
    assert score_a_default == -40.0
    assert score_b_default == -24.0
    assert score_b_default > score_a_default

    custom = {"school_days": -30.0}
    score_a_custom = score_schedule(state, "115590001", sched_a, criteria, weights=custom)["data"]["total_score"]
    score_b_custom = score_schedule(state, "115590001", sched_b, criteria, weights=custom)["data"]["total_score"]
    assert score_a_custom == -80.0
    assert score_b_custom == -84.0
    assert score_a_custom > score_b_custom


@pytest.mark.normal
def test_score_schedule_with_travel_time_fn(state):
    """傳入 travel_time_fn 時，相鄰換棟會累加步行時間並扣分，同棟不扣分。"""
    put_student(state)
    put_course(state, "1150001", [{"day": 2, "period": "2"}], room_id="R101")  # 一教
    put_course(state, "1150002", [{"day": 2, "period": "3"}], room_id="R102")  # 二教
    put_course(state, "1150003", [{"day": 2, "period": "4"}], room_id="R102")  # 二教

    def fake_travel(b1, b2):
        return 0 if b1 == b2 else 12

    result = score_schedule(
        state,
        "115590001",
        ["1150001", "1150002", "1150003"],
        {"student_id": "115590001"},
        travel_time_fn=fake_travel,
    )
    assert result["ok"] is True
    assert result["data"]["metrics"]["total_travel_minutes"] == 12.0
    assert result["data"]["breakdown"]["travel_penalty"] == -6.0


@pytest.mark.normal
def test_score_schedule_merges_enrolled_courses_without_duplicate(state):
    """已選有效課程應納入週課表計算，若 course_ids 重複傳入則去重。"""
    put_student(state)
    put_course(state, "1150001", [{"day": 2, "period": "2"}])
    put_course(state, "1150002", [{"day": 2, "period": "3"}])
    enroll(state, "115590001", "1150001")

    result = score_schedule(state, "115590001", ["1150001", "1150002"], {"student_id": "115590001"})
    assert result["ok"] is True
    assert result["data"]["metrics"]["school_days_count"] == 1
    assert result["data"]["metrics"]["adjacent_pairs_count"] == 1
    assert result["data"]["metrics"]["free_gaps_count"] == 0


# ----------------------------------------------------------------------
# 邊界案例（Boundary）
# ----------------------------------------------------------------------

@pytest.mark.boundary
def test_score_schedule_empty_schedule(state):
    """空課表且無已選課時，所有指標為 0、不發生除以零。"""
    put_student(state)
    result = score_schedule(state, "115590001", [], {"student_id": "115590001"})
    assert result["ok"] is True
    assert result["data"]["total_score"] == 0.0
    assert result["data"]["metrics"]["school_days_count"] == 0
    assert result["data"]["metrics"]["wanted_total"] == 0


@pytest.mark.boundary
def test_score_schedule_period_2_is_not_early_morning(state):
    """第 2 節（09:10）不算早八；單日僅一門課空堂與連堂皆為 0。"""
    put_student(state)
    put_course(state, "1150001", [{"day": 2, "period": "2"}])
    result = score_schedule(state, "115590001", ["1150001"], {"student_id": "115590001"})
    assert result["ok"] is True
    assert result["data"]["metrics"]["early_morning_count"] == 0
    assert result["data"]["metrics"]["free_gaps_count"] == 0
    assert result["data"]["metrics"]["adjacent_pairs_count"] == 0


@pytest.mark.boundary
def test_score_schedule_does_not_mutate_inputs(state):
    """呼叫評分函式不得修改傳入的 criteria 與 weights。"""
    put_student(state)
    put_course(state, "1150001", [{"day": 2, "period": "2"}])
    criteria = {"student_id": "115590001", "wanted_courses": ["1150001"], "preferred_days": [2]}
    weights = {"school_days": -20.0}
    orig_criteria = copy.deepcopy(criteria)
    orig_weights = copy.deepcopy(weights)
    orig_default = copy.deepcopy(DEFAULT_WEIGHTS)

    score_schedule(state, "115590001", ["1150001"], criteria, weights=weights)
    assert criteria == orig_criteria
    assert weights == orig_weights
    assert DEFAULT_WEIGHTS == orig_default


# ----------------------------------------------------------------------
# 錯誤案例（Error）
# ----------------------------------------------------------------------

@pytest.mark.error
def test_score_schedule_unknown_student_and_course(state):
    """學生或課程不存在時回傳 NOT_FOUND 且 data 為 None。"""
    res_student = score_schedule(state, "115590099", [], {})
    assert res_student["ok"] is False
    assert res_student["data"] is None
    assert [e["code"] for e in res_student["errors"]] == ["NOT_FOUND"]

    put_student(state)
    res_course = score_schedule(state, "115590001", ["1150099"], {})
    assert res_course["ok"] is False
    assert res_course["data"] is None
    assert [e["code"] for e in res_course["errors"]] == ["NOT_FOUND"]


@pytest.mark.error
def test_score_schedule_cancelled_course_reports_error(state):
    """待評分課號包含已取消課程時回報 COURSE_CANCELLED。"""
    put_student(state)
    put_course(state, "1150001", [{"day": 2, "period": "2"}])
    cancel_course(state, "1150001")
    result = score_schedule(state, "115590001", ["1150001"], {})
    assert result["ok"] is False
    assert result["data"] is None
    assert [e["code"] for e in result["errors"]] == ["COURSE_CANCELLED"]


@pytest.mark.error
def test_score_schedule_invalid_input_types(state):
    """course_ids 或 weights 型態不合法時回報 INVALID_FIELD 不當機。"""
    put_student(state)
    res1 = score_schedule(state, "115590001", "1150001", {})
    assert res1["ok"] is False
    assert [e["code"] for e in res1["errors"]] == ["INVALID_FIELD"]

    res2 = score_schedule(state, "115590001", [], {}, weights={"school_days": True})
    assert res2["ok"] is False
    assert [e["code"] for e in res2["errors"]] == ["INVALID_FIELD"]