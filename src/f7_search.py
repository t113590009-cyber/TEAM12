"""F7 多條件最佳課表搜尋與評分模組。"""

import math

from src.common.periods import period_index, slots_overlap
from src.common.result import make_error, make_ok, make_result
from src.f1_data import get_student_courses
from src.f8_search import DEFAULT_TIME_LIMIT, search_backtrack, search_brute_force

DEFAULT_WEIGHTS = {
    "wanted_courses": 40.0,
    "compactness": 25.0,
    "preferred_days": 25.0,
    "total_credits": 10.0,
    "travel_time": 0.0,
}


def _course_list_errors(state, course_ids):
    """檢查課號清單型態、存在性與是否已取消。"""
    if not isinstance(course_ids, list):
        return [make_error("INVALID_FIELD", "課號清單必須為 list", {"field": "course_ids"})]
    errors = []
    for cid in course_ids:
        if not isinstance(cid, str):
            errors.append(make_error("INVALID_FIELD", "課號必須為字串", {"field": "course_ids"}))
        elif cid not in state.courses:
            errors.append(make_error("NOT_FOUND", "找不到資料", {"kind": "course", "course_id": cid}))
        elif state.courses[cid].get("status", "active") == "cancelled":
            errors.append(make_error("COURSE_CANCELLED", "課程已取消", {"course_id": cid}))
    return errors


def _criteria_errors(criteria):
    """檢查 criteria 內 wanted_courses 與 preferred_days 的型態與範圍。"""
    errors = []
    if "wanted_courses" in criteria:
        wanted = criteria["wanted_courses"]
        if not isinstance(wanted, list) or any(not isinstance(c, str) for c in wanted):
            errors.append(make_error("INVALID_FIELD", "希望課程必須為字串清單", {"field": "wanted_courses"}))
    if "preferred_days" in criteria:
        days = criteria["preferred_days"]
        if not isinstance(days, list):
            errors.append(make_error("INVALID_FIELD", "偏好星期必須為 list", {"field": "preferred_days"}))
        else:
            for d in days:
                if type(d) is not int or not 1 <= d <= 7:
                    errors.append(make_error("INVALID_PERIOD", "星期必須為 1~7 整數", {"day": d}))
    return errors


def _weights_errors(weights):
    """檢查自訂權重字典：禁止未知鍵，值須為有限數值（排除 bool、inf、nan）。"""
    if weights is None:
        return []
    if not isinstance(weights, dict):
        return [make_error("INVALID_FIELD", "權重設定必須為 dict", {"field": "weights"})]
    unknown = sorted(k for k in weights if k not in DEFAULT_WEIGHTS)
    if unknown:
        return [make_error("INVALID_FIELD", "權重包含未知鍵", {"field": "weights", "unknown_keys": unknown})]
    for k, v in weights.items():
        if type(v) not in (int, float) or not math.isfinite(v):
            return [make_error("INVALID_FIELD", "權重數值不合法", {"field": "weights", "key": k, "value": v})]
    return []


def _validate_score_inputs(state, student_id, course_ids, criteria, weights, travel_time_fn):
    """驗證 score_schedule 傳入參數，一次收集全部錯誤。"""
    errors = []
    if not isinstance(student_id, str):
        errors.append(make_error("INVALID_FIELD", "學號必須為字串", {"field": "student_id"}))
    elif student_id not in state.students:
        errors.append(make_error("NOT_FOUND", "找不到資料", {"kind": "student", "student_id": student_id}))
    errors.extend(_course_list_errors(state, course_ids))
    if not isinstance(criteria, dict):
        errors.append(make_error("INVALID_FIELD", "條件必須為 dict", {"field": "criteria"}))
    else:
        errors.extend(_criteria_errors(criteria))
    errors.extend(_weights_errors(weights))
    if travel_time_fn is not None and not callable(travel_time_fn):
        errors.append(make_error("INVALID_FIELD", "移動時間函式必須可呼叫", {"field": "travel_time_fn"}))
    return errors


def _schedule_conflict_errors(state, all_course_ids):
    """檢查課表內課程時段是否互相衝堂。"""
    errors = []
    for i, cid_a in enumerate(all_course_ids):
        slots_a = state.courses[cid_a].get("slots", [])
        for cid_b in all_course_ids[i + 1:]:
            for s_a in slots_a:
                if any(slots_overlap(s_a, s_b) for s_b in state.courses[cid_b].get("slots", [])):
                    errors.append(make_error(
                        "STUDENT_CONFLICT", "課程時段衝堂",
                        {"course_id": cid_a, "with_id": cid_b, "day": s_a["day"], "period": s_a["period"]},
                    ))
                    return errors
    return errors


def _collect_slots(state, all_course_ids):
    """展開所有課程的 (day, period_idx, building) 清單。"""
    slots = []
    for cid in all_course_ids:
        course = state.courses[cid]
        building = state.rooms.get(course.get("room_id"), {}).get("building", "")
        for slot in course.get("slots", []):
            p_idx = period_index(slot.get("period"))
            if p_idx is not None:
                slots.append((slot["day"], p_idx, building))
    return slots


def _pair_travel_minutes(b_curr, b_next, travel_time_fn, errors):
    """計算相鄰兩堂課換棟移動分鐘數；異常或不可達時記錄錯誤。"""
    if travel_time_fn is None or b_curr == b_next:
        return 0.0
    try:
        val = travel_time_fn(b_curr, b_next)
    except Exception as exc:
        errors.append(make_error("INVALID_TRAVEL_TIME", "移動時間函式執行發生例外",
                                 {"from_building": b_curr, "to_building": b_next, "error": type(exc).__name__}))
        return 0.0
    if type(val) in (int, float) and math.isinf(val) and val > 0:
        errors.append(make_error("UNREACHABLE_BUILDING", "建築物間路徑不連通",
                                 {"from_building": b_curr, "to_building": b_next, "value": "inf"}))
        return 0.0
    if type(val) not in (int, float) or not math.isfinite(val) or val < 0:
        errors.append(make_error("INVALID_TRAVEL_TIME", "移動時間回傳值不合法",
                                 {"from_building": b_curr, "to_building": b_next, "value": val}))
        return 0.0
    return float(val)


def _day_summary(items, travel_time_fn, errors):
    """統計單日的 (空堂數, 連堂對數, 移動分鐘數)。"""
    sorted_items = sorted(items, key=lambda item: item[0])
    periods = sorted({p for p, _ in sorted_items})
    free_gaps = (periods[-1] - periods[0] + 1) - len(periods)

    adjacent_pairs = 0
    travel_minutes = 0.0
    for (p_curr, b_curr), (p_next, b_next) in zip(sorted_items, sorted_items[1:]):
        if p_next - p_curr == 1:
            adjacent_pairs += 1
            travel_minutes += _pair_travel_minutes(b_curr, b_next, travel_time_fn, errors)
    return free_gaps, adjacent_pairs, travel_minutes


def _daily_metrics(slots, travel_time_fn):
    """彙總七天指標與移動時間錯誤：(指標 tuple, errors)。"""
    by_day = {}
    for day, p_idx, building in slots:
        by_day.setdefault(day, []).append((p_idx, building))

    free_gaps, adjacent_pairs, travel_minutes, errors = 0, 0, 0.0, []
    for items in by_day.values():
        gaps, pairs, minutes = _day_summary(items, travel_time_fn, errors)
        free_gaps += gaps
        adjacent_pairs += pairs
        travel_minutes += minutes

    max_pairs = len(slots) - len(by_day)
    compact_ratio = (adjacent_pairs / max_pairs) if max_pairs > 0 else (1.0 if slots else 0.0)
    return (len(by_day), free_gaps, adjacent_pairs, compact_ratio, travel_minutes), errors


def _preference_and_credit_ratios(state, student_id, all_course_ids, slots, criteria):
    """計算偏好課程、偏好星期與總學分正規化比例（0.0~1.0）。"""
    wanted = set(criteria.get("wanted_courses", []))
    wanted_total = len(wanted)
    wanted_count = len(wanted & set(all_course_ids))
    wanted_ratio = (wanted_count / wanted_total) if wanted_total else 0.0

    preferred_days = set(criteria.get("preferred_days", []))
    pref_ratio = (
        sum(1 for day, _, _ in slots if day in preferred_days) / len(slots)
        if preferred_days and slots else 0.0
    )

    total_credits = sum(state.courses[cid].get("credits", 0) for cid in all_course_ids)
    credit_limit = state.students[student_id].get("credit_limit", 24)
    credit_ratio = min(total_credits / credit_limit, 1.0) if credit_limit > 0 else 0.0
    return (wanted_count, wanted_total, wanted_ratio, pref_ratio, total_credits, credit_ratio)


def _build_score_output(metrics, raw_factors, weights):
    """依權重組裝 breakdown、metrics 與 total_score。"""
    active_weights = {**DEFAULT_WEIGHTS, **(weights or {})}
    breakdown = {key: round(value * active_weights[key], 4) + 0.0 for key, value in raw_factors.items()}
    return make_ok({
        "total_score": round(sum(breakdown.values()), 4) + 0.0,
        "breakdown": breakdown,
        "metrics": metrics,
    })


def score_schedule(state, student_id, course_ids, criteria, weights=None, travel_time_fn=None):
    """計算一組課表的偏好評分與明細。

    Input: state、學號、待評估課號清單、criteria 偏好條件、自訂權重 dict、移動時間函式。
    Process: 驗證輸入 -> 檢查衝堂 -> 合併已選有效課程並去重 -> 計算正規化指標與加權總分。
    Output: {ok, data={total_score, breakdown, metrics}, errors}。
    Boundary: 空課表回傳 0.0；未傳 travel_time_fn 或權重為 0 時移動時間不計分；不修改任何輸入物件。
    """
    safe_criteria = {} if criteria is None else criteria
    errors = _validate_score_inputs(state, student_id, course_ids, safe_criteria, weights, travel_time_fn)
    if errors:
        return make_result(None, errors)

    all_course_ids = sorted(set(get_student_courses(state, student_id)["data"]) | set(course_ids))
    conflict_errors = _schedule_conflict_errors(state, all_course_ids)
    if conflict_errors:
        return make_result(None, conflict_errors)

    slots = _collect_slots(state, all_course_ids)
    wanted_count, wanted_total, wanted_ratio, pref_ratio, total_credits, credit_ratio = (
        _preference_and_credit_ratios(state, student_id, all_course_ids, slots, safe_criteria)
    )
    (school_days, free_gaps, adjacent_pairs, compact_ratio, travel_minutes), travel_errors = (
        _daily_metrics(slots, travel_time_fn)
    )
    if travel_errors:
        return make_result(None, travel_errors)

    raw_factors = {
        "wanted_courses": wanted_ratio,
        "compactness": compact_ratio,
        "preferred_days": pref_ratio,
        "total_credits": credit_ratio,
        "travel_time": travel_minutes,
    }
    metrics = {
        "wanted_count": wanted_count,
        "wanted_total": wanted_total,
        "compactness_ratio": round(compact_ratio, 4),
        "preferred_slot_ratio": round(pref_ratio, 4),
        "total_credits": total_credits,
        "school_days_count": school_days,
        "free_gaps_count": free_gaps,
        "adjacent_pairs_count": adjacent_pairs,
        "total_travel_minutes": travel_minutes,
    }
    return _build_score_output(metrics, raw_factors, weights)

def _rank_solutions(state, student_id, solutions, criteria, weights, travel_time_fn):
    """對每組可行課表呼叫 score_schedule 評分，依 (-total_score, course_ids) 排序。"""
    ranked = []
    for sol in solutions:
        scored = score_schedule(state, student_id, sol["course_ids"], criteria, weights, travel_time_fn)
        if not scored["ok"]:
            return None, scored
        ranked.append({
            "course_ids": sol["course_ids"],
            "total_credits": sol["total_credits"],
            "total_score": scored["data"]["total_score"],
            "breakdown": scored["data"]["breakdown"],
        })
    ranked.sort(key=lambda item: (-item["total_score"], item["course_ids"]))
    return ranked, None

def search_schedules(state, criteria, weights=None, travel_time_fn=None,
                     algorithm="backtrack", time_limit=DEFAULT_TIME_LIMIT):
    """串接 F8 搜尋與 F7 score_schedule，回傳依評分排序的可行課表清單。

    Input: state、criteria（同 F5）、weights、travel_time_fn、algorithm（backtrack/brute_force）
    Process: 呼叫對應 F8 搜尋 -> 無解回 NO_FEASIBLE_SCHEDULE -> 逐一呼叫 score_schedule 評分並排
    Output: {ok, data={student_id, schedules}, errors}；依 (-total_score, course_ids) 排序
    Boundary: algorithm 非法回 INVALID_FIELD；F8 或評分發生錯誤時原樣回傳；不修改輸入物件
    """
    solvers = {"backtrack": search_backtrack, "brute_force": search_brute_force}
    if algorithm not in solvers:
        return make_result(None, [make_error("INVALID_FIELD", "不支援的搜尋演算法", {"field": "algorithm"})])
    found = solvers[algorithm](state, criteria, time_limit=time_limit)
    if not found["ok"]:
        return found
    student_id = found["data"]["student_id"]
    solutions = found["data"]["solutions"]
    if not solutions:
        return make_result(None, [make_error("NO_FEASIBLE_SCHEDULE", "無可行課表", {"student_id": student_id})])
    ranked, error_result = _rank_solutions(state, student_id, solutions, criteria, weights, travel_time_fn)
    if error_result is not None:
        return error_result
    return make_ok({"student_id": student_id, "schedules": ranked})
