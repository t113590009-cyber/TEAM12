"""F8 窮舉與回溯搜尋：找出所有可行課表。"""

import math
import time

from src.common.result import make_error, make_ok, make_result
from src.common.state import State
from src.common.validators import DEFAULT_CREDIT_LIMIT
from src.f1_data import get_student_credits
from src.f2_enrollment import check_enrollment
from src.f5_filter import filter_courses

DEFAULT_TIME_LIMIT = 10.0


class _TimeUp(Exception):
    pass


def search_backtrack(state, criteria, time_limit=DEFAULT_TIME_LIMIT):
    """以回溯找出所有可行課表。"""
    errors = []
    if time_limit is not None and (type(time_limit) not in (int, float)
                                   or not math.isfinite(time_limit) or time_limit < 0):
        errors.append(make_error("INVALID_FIELD", "時間上限必須為非負數值", {"field": "time_limit"}))
    filtered = filter_courses(state, criteria)
    errors.extend(filtered["errors"])
    if errors:
        return make_result(None, errors)

    student_id = criteria["student_id"]
    candidates = sorted(c["course_id"] for c in filtered["data"]["candidates"])
    credits_of = {cid: state.courses[cid]["credits"] for cid in candidates}
    required = {cid for cid in criteria.get("required_courses", []) if cid in credits_of}
    limit = state.students[student_id].get("credit_limit", DEFAULT_CREDIT_LIMIT)
    max_credits = min(int(criteria.get("max_credits", limit)), limit)
    min_credits = int(criteria.get("min_credits", 0))
    work = State(courses=state.courses, students=state.students, rooms=state.rooms,
                 activities=state.activities, enrollments=set(state.enrollments),
                 activity_signups=state.activity_signups)
    start = time.perf_counter()
    solutions = []
    nodes = 0
    chosen = []

    def visit(i, credits):
        nonlocal nodes
        nodes += 1
        if time_limit is not None and time.perf_counter() - start >= time_limit:
            raise _TimeUp
        if credits + sum(credits_of[c] for c in candidates[i:]) < min_credits:
            return
        if i == len(candidates):
            solutions.append({"course_ids": list(chosen), "total_credits": credits})
            return
        cid = candidates[i]
        check = check_enrollment(work, student_id, cid)
        if check["ok"] and check["data"]["new_credits"] <= max_credits:
            work.enrollments.add((student_id, cid))
            chosen.append(cid)
            visit(i + 1, check["data"]["new_credits"])
            chosen.pop()
            work.enrollments.discard((student_id, cid))
        if cid not in required:
            visit(i + 1, credits)

    try:
        visit(0, get_student_credits(state, student_id)["data"])
    except _TimeUp:
        return make_result(None, [make_error(
            "TIME_LIMIT_EXCEEDED", "搜尋超過時間上限",
            {"algorithm": "backtrack", "time_limit": time_limit, "nodes": nodes})])
    solutions.sort(key=lambda s: s["course_ids"])
    return make_ok({
        "student_id": student_id,
        "solutions": solutions,
        "stats": {"algorithm": "backtrack", "candidates": len(candidates),
                  "nodes": nodes, "elapsed": time.perf_counter() - start},
    })
