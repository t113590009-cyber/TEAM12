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
    """預設權重（40/25/25/10/0）下，各項指標、breakdown 與 total_score 計算正確。"""
    put_student(state)
    put_course(state, "1150001", [{"day": 2, "period": "1"}, {"day": 2, "period": "3"}], room_id="R101", credits=3)
    put_course(state, "1150002", [{"day": 4, "period": "2"}, {"day": 4, "period": "3"}], room_id="R102", credits=3)
    put_course(state, "1150003", [{"day": 5, "period": "5"}], room_id="R101", credits=3)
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
        "compactness_ratio": 0.5,
        "preferred_slot_ratio": 0.5,
        "total_credits": 6,
        "school_days_count": 2,
        "free_gaps_count": 1,
        "adjacent_pairs_count": 1,
        "total_travel_minutes": 0.0,
    }
    assert data["breakdown"] == {
        "wanted_courses": 20.0,
        "compactness": 12.5,
        "preferred_days": 12.5,
        "total_credits": 2.5,
        "travel_time": 0.0,
    }
    assert data["total_score"] == 47.5


@pytest.mark.normal
def test_score_schedule_custom_weights_changes_ranking(state):
    """調高 compactness 權重時，兩份課表的推薦順序會反轉。"""
    put_student(state)
    # 課表 A：集中 2 天（週二、四），各 1 空堂、1 連堂（compactness = 2/4 = 0.5），6 學分
    put_course(state, "1150001", [{"day": 2, "period": "1"}, {"day": 2, "period": "2"}, {"day": 2, "period": "4"}], credits=3)
    put_course(state, "1150002", [{"day": 4, "period": "1"}, {"day": 4, "period": "2"}, {"day": 4, "period": "4"}], credits=3)
    # 課表 B：分散 3 天（週一、三、五），0 空堂、2 連堂（compactness = 2/2 = 1.0），3 學分
    put_course(state, "1150003", [{"day": 1, "period": "2"}, {"day": 1, "period": "3"}], credits=1)
    put_course(state, "1150004", [{"day": 3, "period": "5"}, {"day": 3, "period": "6"}], credits=1)
    put_course(state, "1150005", [{"day": 5, "period": "7"}], credits=1)

    sched_a = ["1150001", "1150002"]
    sched_b = ["1150003", "1150004", "1150005"]
    criteria = {"student_id": "115590001"}

    # 預設權重（compactness=25, total_credits=10）下，B 緊湊度高勝出
    score_a_default = score_schedule(state, "115590001", sched_a, criteria)["data"]["total_score"]
    score_b_default = score_schedule(state, "115590001", sched_b, criteria)["data"]["total_score"]
    assert score_a_default == 15.0
    assert score_b_default == 26.25
    assert score_b_default > score_a_default

    # 調高 total_credits 權重至 100 時，學分高的 A 反轉勝出
    custom = {"total_credits": 100.0}
    score_a_custom = score_schedule(state, "115590001", sched_a, criteria, weights=custom)["data"]["total_score"]
    score_b_custom = score_schedule(state, "115590001", sched_b, criteria, weights=custom)["data"]["total_score"]
    assert score_a_custom == 37.5
    assert score_b_custom == 37.5
    custom_high = {"total_credits": 120.0}
    assert (
        score_schedule(state, "115590001", sched_a, criteria, weights=custom_high)["data"]["total_score"]
        > score_schedule(state, "115590001", sched_b, criteria, weights=custom_high)["data"]["total_score"]
    )


@pytest.mark.normal
def test_score_schedule_with_travel_time_fn(state):
    """預設 travel_time 權重為 0 不扣分；傳入自訂負權重時才依步行時間扣分。"""
    put_student(state)
    put_course(state, "1150001", [{"day": 2, "period": "2"}], room_id="R101")  # 一教
    put_course(state, "1150002", [{"day": 2, "period": "3"}], room_id="R102")  # 二教
    put_course(state, "1150003", [{"day": 2, "period": "4"}], room_id="R102")  # 二教

    def fake_travel(b1, b2):
        return 0 if b1 == b2 else 12

    result_default = score_schedule(
        state, "115590001", ["1150001", "1150002", "1150003"], {},
        travel_time_fn=fake_travel,
    )
    assert result_default["ok"] is True
    assert result_default["data"]["metrics"]["total_travel_minutes"] == 12.0
    assert result_default["data"]["breakdown"]["travel_time"] == 0.0

    result_custom = score_schedule(
        state, "115590001", ["1150001", "1150002", "1150003"], {},
        weights={"travel_time": -0.5}, travel_time_fn=fake_travel,
    )
    assert result_custom["data"]["breakdown"]["travel_time"] == -6.0


@pytest.mark.normal
def test_score_schedule_merges_enrolled_courses_without_duplicate(state):
    """已選有效課程應納入週課表計算，若 course_ids 重複傳入則去重。"""
    put_student(state)
    put_course(state, "1150001", [{"day": 2, "period": "2"}], credits=3)
    put_course(state, "1150002", [{"day": 2, "period": "3"}], credits=3)
    enroll(state, "115590001", "1150001")

    result = score_schedule(state, "115590001", ["1150001", "1150002"], {"student_id": "115590001"})
    assert result["ok"] is True
    assert result["data"]["metrics"]["school_days_count"] == 1
    assert result["data"]["metrics"]["adjacent_pairs_count"] == 1
    assert result["data"]["metrics"]["free_gaps_count"] == 0
    assert result["data"]["metrics"]["total_credits"] == 6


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
    assert result["data"]["metrics"]["total_credits"] == 0


@pytest.mark.boundary
def test_score_schedule_single_course_per_day_full_compactness(state):
    """單日僅一門課時無空堂，compactness_ratio 為 1.0。"""
    put_student(state)
    put_course(state, "1150001", [{"day": 2, "period": "2"}])
    result = score_schedule(state, "115590001", ["1150001"], {"student_id": "115590001"})
    assert result["ok"] is True
    assert result["data"]["metrics"]["compactness_ratio"] == 1.0
    assert result["data"]["metrics"]["free_gaps_count"] == 0
    assert result["data"]["metrics"]["adjacent_pairs_count"] == 0


@pytest.mark.boundary
def test_score_schedule_does_not_mutate_inputs(state):
    """呼叫評分函式不得修改傳入的 criteria 與 weights。"""
    put_student(state)
    put_course(state, "1150001", [{"day": 2, "period": "2"}])
    criteria = {"student_id": "115590001", "wanted_courses": ["1150001"], "preferred_days": [2]}
    weights = {"compactness": 30.0}
    orig_criteria = copy.deepcopy(criteria)
    orig_weights = copy.deepcopy(weights)
    orig_default = copy.deepcopy(DEFAULT_WEIGHTS)

    score_schedule(state, "115590001", ["1150001"], criteria, weights=weights)
    assert criteria == orig_criteria
    assert weights == orig_weights
    assert DEFAULT_WEIGHTS == orig_default


@pytest.mark.boundary
def test_score_schedule_ignores_cancelled_enrolled_course(state):
    """已選但被取消的課程不應納入週課表或 wanted_courses 計算。"""
    put_student(state)
    put_course(state, "1150001", [{"day": 2, "period": "2"}])
    enroll(state, "115590001", "1150001")
    cancel_course(state, "1150001")

    res = score_schedule(state, "115590001", [], {"wanted_courses": ["1150001"]})
    assert res["ok"] is True
    assert res["data"]["metrics"]["school_days_count"] == 0
    assert res["data"]["metrics"]["wanted_count"] == 0
    assert res["data"]["metrics"]["total_credits"] == 0
    assert res["data"]["total_score"] == 0.0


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

    res2 = score_schedule(state, "115590001", [], {}, weights={"compactness": True})
    assert res2["ok"] is False
    assert [e["code"] for e in res2["errors"]] == ["INVALID_FIELD"]


@pytest.mark.error
def test_score_schedule_invalid_criteria_fields(state):
    """wanted_courses 含不可雜湊元素或為字串、preferred_days 非 list 均回報 INVALID_FIELD。"""
    put_student(state)
    put_course(state, "1150001", [{"day": 2, "period": "2"}])

    res1 = score_schedule(state, "115590001", ["1150001"], {"wanted_courses": [["x"]]})
    assert res1["ok"] is False
    assert [e["code"] for e in res1["errors"]] == ["INVALID_FIELD"]

    res2 = score_schedule(state, "115590001", ["1150001"], {"wanted_courses": "1150001"})
    assert res2["ok"] is False
    assert [e["code"] for e in res2["errors"]] == ["INVALID_FIELD"]

    res3 = score_schedule(state, "115590001", ["1150001"], {"preferred_days": 5})
    assert res3["ok"] is False
    assert [e["code"] for e in res3["errors"]] == ["INVALID_FIELD"]


@pytest.mark.error
def test_score_schedule_weights_unknown_key_and_nonfinite(state):
    """weights 含未知鍵或 nan/inf 時回報 INVALID_FIELD。"""
    put_student(state)
    for bad_weights in (
        {"foo": 1},
        {"compactness": float("nan")},
        {"compactness": float("inf")},
    ):
        res = score_schedule(state, "115590001", [], {}, weights=bad_weights)
        assert res["ok"] is False
        assert [e["code"] for e in res["errors"]] == ["INVALID_FIELD"]


@pytest.mark.error
def test_score_schedule_non_callable_travel_time_fn(state):
    """travel_time_fn 非可呼叫物件時回報 INVALID_FIELD。"""
    put_student(state)
    for bad_fn in (5, "walk"):
        res = score_schedule(state, "115590001", [], {}, travel_time_fn=bad_fn)
        assert res["ok"] is False
        assert res["data"] is None
        assert [e["code"] for e in res["errors"]] == ["INVALID_FIELD"]
        assert res["errors"][0]["detail"] == {"field": "travel_time_fn"}


@pytest.mark.error
def test_score_schedule_travel_time_fn_errors(state):
    """travel_time_fn 回傳異常值回報 INVALID_TRAVEL_TIME，回傳 inf 回報 UNREACHABLE_BUILDING，detail 含建築鍵名。"""
    put_student(state)
    put_course(state, "1150001", [{"day": 2, "period": "2"}], room_id="R101")
    put_course(state, "1150002", [{"day": 2, "period": "3"}], room_id="R102")

    for bad_val in (None, -5, float("nan")):
        res = score_schedule(
            state, "115590001", ["1150001", "1150002"], {},
            travel_time_fn=lambda a, b, v=bad_val: v,
        )
        assert res["ok"] is False
        assert [e["code"] for e in res["errors"]] == ["INVALID_TRAVEL_TIME"]
        detail = res["errors"][0]["detail"]
        assert detail["from_building"] == "一教"
        assert detail["to_building"] == "二教"

    res_inf = score_schedule(
        state, "115590001", ["1150001", "1150002"], {},
        travel_time_fn=lambda a, b: float("inf"),
    )
    assert res_inf["ok"] is False
    assert [e["code"] for e in res_inf["errors"]] == ["UNREACHABLE_BUILDING"]
    detail_inf = res_inf["errors"][0]["detail"]
    assert detail_inf["from_building"] == "一教"
    assert detail_inf["to_building"] == "二教"


@pytest.mark.error
def test_score_schedule_travel_time_fn_raises_exception(state):
    """travel_time_fn 內部拋出例外時攔截並轉為 INVALID_TRAVEL_TIME。"""
    put_student(state)
    put_course(state, "1150001", [{"day": 2, "period": "2"}], room_id="R101")
    put_course(state, "1150002", [{"day": 2, "period": "3"}], room_id="R102")

    def broken_travel(b1, b2):
        return 1 / 0

    res = score_schedule(
        state, "115590001", ["1150001", "1150002"], {},
        travel_time_fn=broken_travel,
    )
    assert res["ok"] is False
    assert res["data"] is None
    assert [e["code"] for e in res["errors"]] == ["INVALID_TRAVEL_TIME"]
    detail = res["errors"][0]["detail"]
    assert detail["from_building"] == "一教"
    assert detail["to_building"] == "二教"


@pytest.mark.error
def test_score_schedule_conflict_courses_reports_student_conflict(state):
    """course_ids 內部課程互相衝堂時回報 STUDENT_CONFLICT。"""
    put_student(state)
    put_course(state, "1150001", [{"day": 2, "period": "2"}], room_id="R101")
    put_course(state, "1150002", [{"day": 2, "period": "2"}], room_id="R102")

    res = score_schedule(state, "115590001", ["1150001", "1150002"], {})
    assert res["ok"] is False
    assert res["data"] is None
    assert [e["code"] for e in res["errors"]] == ["STUDENT_CONFLICT"]