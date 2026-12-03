"""F7 多條件最佳課表搜尋與評分模組。"""

from src.common.periods import period_index
from src.common.result import make_error, make_ok, make_result
from src.f1_data import get_student_courses

DEFAULT_WEIGHTS = {
    "wanted_ratio": 30.0,
    "preferred_days": 15.0,
    "school_days": -10.0,
    "free_gaps": -5.0,
    "early_morning": -8.0,
    "compactness": 3.0,
    "travel_penalty": -0.5,
}


def _validate_score_inputs(state, student_id, course_ids, criteria, weights):
    """驗證 score_schedule 傳入參數，回傳錯誤清單。"""
    errors = []
    if not isinstance(student_id, str):
        errors.append(make_error("INVALID_FIELD", "學號必須為字串", {"field": "student_id"}))
    elif student_id not in state.students:
        errors.append(make_error("NOT_FOUND", "找不到資料", {"kind": "student", "student_id": student_id}))

    if not isinstance(course_ids, list):
        errors.append(make_error("INVALID_FIELD", "課號清單必須為 list", {"field": "course_ids"}))
    else:
        for cid in course_ids:
            if not isinstance(cid, str):
                errors.append(make_error("INVALID_FIELD", "課號必須為字串", {"field": "course_ids"}))
            elif cid not in state.courses:
                errors.append(make_error("NOT_FOUND", "找不到資料", {"kind": "course", "course_id": cid}))
            elif state.courses[cid].get("status", "active") == "cancelled":
                errors.append(make_error("COURSE_CANCELLED", "課程已取消", {"course_id": cid}))

    if not isinstance(criteria, dict):
        errors.append(make_error("INVALID_FIELD", "條件必須為 dict", {"field": "criteria"}))

    if weights is not None:
        if not isinstance(weights, dict) or any(
            isinstance(v, bool) or not isinstance(v, (int, float)) for v in weights.values()
        ):
            errors.append(make_error("INVALID_FIELD", "權重設定不合法", {"field": "weights"}))

    return errors


def _collect_slots(state, all_course_ids):
    """展開所有課程的 (day, period_idx, building) 清單。"""
    slots = []
    for cid in all_course_ids:
        course = state.courses[cid]
        building = state.rooms.get(course["room_id"], {}).get("building", "")
        for slot in course.get("slots", []):
            p_idx = period_index(slot.get("period"))
            if p_idx is not None:
                slots.append((slot["day"], p_idx, building))
    return slots


def _daily_metrics(slots, travel_time_fn):
    """計算每日相關指標：到校天數、空堂、早八、相鄰連堂與跨棟移動時間。"""
    by_day = {}
    for day, p_idx, building in slots:
        by_day.setdefault(day, []).append((p_idx, building))

    free_gaps = 0
    adjacent_pairs = 0
    travel_minutes = 0.0

    for items in by_day.values():
        items.sort(key=lambda item: item[0])
        periods = sorted({p for p, _ in items})
        free_gaps += (periods[-1] - periods[0] + 1) - len(periods)

        for index in range(len(items) - 1):
            p_curr, b_curr = items[index]
            p_next, b_next = items[index + 1]
            if p_next - p_curr == 1:
                adjacent_pairs += 1
                if travel_time_fn is not None and b_curr != b_next:
                    minutes = travel_time_fn(b_curr, b_next)
                    if not isinstance(minutes, bool) and isinstance(minutes, (int, float)) and minutes >= 0:
                        travel_minutes += float(minutes)

    early_morning = sum(1 for _, p_idx, _ in slots if p_idx == 1)
    return len(by_day), free_gaps, early_morning, adjacent_pairs, travel_minutes


def score_schedule(state, student_id, course_ids, criteria, weights=None, travel_time_fn=None):
    """計算一組課表的偏好評分與明細。

    Input: state、學號、待評估課號清單、criteria 偏好條件、自訂權重 dict、移動時間函式。
    Process: 驗證輸入 -> 合併已選有效課程並去重 -> 計算各偏好指標 -> 依權重加權加總。
    Output: {ok, data={total_score, breakdown, metrics}, errors}。
    Boundary: 空課表回傳 0.0；未傳 travel_time_fn 時移動時間扣分為 0.0；不修改任何輸入物件。
    """
    errors = _validate_score_inputs(state, student_id, course_ids, criteria, weights)
    if errors:
        return make_result(None, errors)

    enrolled = get_student_courses(state, student_id)["data"]
    all_course_ids = sorted(set(enrolled) | set(course_ids))
    slots = _collect_slots(state, all_course_ids)

    wanted = set(criteria.get("wanted_courses", []))
    wanted_total = len(wanted)
    wanted_count = len(wanted & set(all_course_ids))
    wanted_ratio = (wanted_count / wanted_total) if wanted_total else 0.0

    preferred_days = set(criteria.get("preferred_days", []))
    pref_ratio = (
        sum(1 for day, _, _ in slots if day in preferred_days) / len(slots)
        if preferred_days and slots else 0.0
    )

    school_days, free_gaps, early_morning, adjacent_pairs, travel_minutes = _daily_metrics(
        slots, travel_time_fn
    )

    active_weights = {**DEFAULT_WEIGHTS, **(weights or {})}
    breakdown = {
        "wanted_ratio": wanted_ratio * active_weights["wanted_ratio"] + 0.0,
        "preferred_days": pref_ratio * active_weights["preferred_days"] + 0.0,
        "school_days": school_days * active_weights["school_days"] + 0.0,
        "free_gaps": free_gaps * active_weights["free_gaps"] + 0.0,
        "early_morning": early_morning * active_weights["early_morning"] + 0.0,
        "compactness": adjacent_pairs * active_weights["compactness"] + 0.0,
        "travel_penalty": travel_minutes * active_weights["travel_penalty"] + 0.0,
    }
    metrics = {
        "wanted_count": wanted_count,
        "wanted_total": wanted_total,
        "preferred_slot_ratio": pref_ratio,
        "school_days_count": school_days,
        "free_gaps_count": free_gaps,
        "early_morning_count": early_morning,
        "adjacent_pairs_count": adjacent_pairs,
        "total_travel_minutes": travel_minutes,
    }
    return make_ok({
        "total_score": sum(breakdown.values()) + 0.0,
        "breakdown": breakdown,
        "metrics": metrics,
    })