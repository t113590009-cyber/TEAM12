"""F8 窮舉與回溯搜尋：找出所有可行課表。

可行性檢查一律重用 F5 filter_courses（初篩與條件矛盾）與 F2 check_enrollment
（逐門加選檢查），本模組只負責列舉組合。窮舉與回溯共用 _prepare、_work_state、
_try_add、_make_solution，回傳格式相同，可直接比對解集合。
"""

import itertools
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
    """搜尋逾時，只在本模組內部使用，不會拋到外面。"""


def _time_limit_errors(time_limit):
    """time_limit 須為 None 或非負有限數值（排除 bool）。"""
    if time_limit is None:
        return []
    if type(time_limit) not in (int, float) or not math.isfinite(time_limit) or time_limit < 0:
        return [make_error("INVALID_FIELD", "時間上限必須為非負數值", {"field": "time_limit"})]
    return []


def _prepare(state, criteria, time_limit):
    """驗證輸入並整理搜尋所需資料。

    Input: state、criteria（同 F5）、time_limit
    Process: 檢查 time_limit，呼叫 F5 filter_courses 取得候選並檢查條件矛盾
    Output: (搜尋資料 dict, errors)；有錯誤時搜尋資料為 None
    Boundary: time_limit 與 F5 的錯誤一起回報；候選依課號排序
    """
    errors = _time_limit_errors(time_limit)
    filtered = filter_courses(state, criteria)
    errors = errors + filtered["errors"]
    if errors:
        return None, errors
    student_id = criteria["student_id"]
    candidates = sorted(c["course_id"] for c in filtered["data"]["candidates"])
    limit = state.students[student_id].get("credit_limit", DEFAULT_CREDIT_LIMIT)
    return {
        "student_id": student_id,
        "candidates": candidates,
        "credits": {cid: state.courses[cid]["credits"] for cid in candidates},
        "required": {cid for cid in criteria.get("required_courses", []) if cid in candidates},
        "min_credits": int(criteria.get("min_credits", 0)),
        "max_credits": min(int(criteria.get("max_credits", limit)), limit),
        "base_credits": get_student_credits(state, student_id)["data"],
    }, []


def _work_state(state):
    """工作用 State：只複製 enrollments，其餘欄位共用（搜尋時唯讀）。"""
    return State(courses=state.courses, students=state.students, rooms=state.rooms,
                 activities=state.activities, enrollments=set(state.enrollments),
                 activity_signups=state.activity_signups)


def _try_add(work, student_id, course_id, max_credits):
    """呼叫 F2 檢查能否再加一門；可以時回傳加選後學分，否則回傳 None。"""
    check = check_enrollment(work, student_id, course_id)
    if not check["ok"] or check["data"]["new_credits"] > max_credits:
        return None
    return check["data"]["new_credits"]


def _make_solution(course_ids, credits):
    """一組可行課表的輸出格式。"""
    return {"course_ids": sorted(course_ids), "total_credits": credits}


def _finish(algorithm, prep, solutions, nodes, start):
    """排序解並組出成功回傳。"""
    solutions.sort(key=lambda s: s["course_ids"])
    return make_ok({
        "student_id": prep["student_id"],
        "solutions": solutions,
        "stats": {"algorithm": algorithm, "candidates": len(prep["candidates"]),
                  "nodes": nodes, "elapsed": time.perf_counter() - start},
    })


def _time_up_result(algorithm, time_limit, nodes):
    """逾時回傳，不附部分結果。"""
    return make_result(None, [make_error(
        "TIME_LIMIT_EXCEEDED", "搜尋超過時間上限",
        {"algorithm": algorithm, "time_limit": time_limit, "nodes": nodes})])

def _time_up(start, time_limit):
    """是否已超過時間上限。"""
    return time_limit is not None and time.perf_counter() - start >= time_limit

class _Backtracker:
    """回溯搜尋的狀態：目前選的課、工作用 State、節點數與找到的解。"""

    def __init__(self, state, prep, time_limit):
        self.prep = prep
        self.work = _work_state(state)
        self.time_limit = time_limit
        self.start = time.perf_counter()
        self.chosen = []
        self.solutions = []
        self.nodes = 0
        credits = prep["credits"]
        # suffix[i]：第 i 門以後候選課程的學分總和，用於下限剪枝
        self.suffix = [0] * (len(prep["candidates"]) + 1)
        for i in range(len(prep["candidates"]) - 1, -1, -1):
            self.suffix[i] = self.suffix[i + 1] + credits[prep["candidates"][i]]

    def _check_time(self):
        if _time_up(self.start, self.time_limit):
            raise _TimeUp

    def visit(self, i, credits):
        """第 i 層決定第 i 門候選選或不選；credits 為目前總學分。"""
        self.nodes += 1
        self._check_time()
        if credits + self.suffix[i] < self.prep["min_credits"]:
            return  # 剩下的全選也到不了下限
        candidates = self.prep["candidates"]
        if i == len(candidates):
            self.solutions.append(_make_solution(self.chosen, credits))
            return
        course_id = candidates[i]
        self._visit_take(i, course_id)
        if course_id not in self.prep["required"]:
            self.visit(i + 1, credits)

    def _visit_take(self, i, course_id):
        """選這門課的分支：F2 檢查不過就剪掉。"""
        student_id = self.prep["student_id"]
        new_credits = _try_add(self.work, student_id, course_id, self.prep["max_credits"])
        if new_credits is None:
            return
        self.work.enrollments.add((student_id, course_id))
        self.chosen.append(course_id)
        self.visit(i + 1, new_credits)
        self.chosen.pop()
        self.work.enrollments.discard((student_id, course_id))


def search_backtrack(state, criteria, time_limit=DEFAULT_TIME_LIMIT):
    """以回溯法找出所有可行課表。

    Input: state、criteria（同 F5 filter_courses）、time_limit（秒，None 不設上限）
    Process: F5 初篩 -> 依課號逐門決定選或不選；F2 檢查不過或學分超過上限就不走選的分支，
             目前學分加剩餘候選學分仍不到下限就整支放棄
    Output: {ok, data={student_id, solutions, stats}, errors}；solutions 依 course_ids 排序
    Boundary: 無可行解時 ok=True、solutions=[]；逾時回 TIME_LIMIT_EXCEEDED 不附部分結果；
              不修改 state 與 criteria
    """
    prep, errors = _prepare(state, criteria, time_limit)
    if errors:
        return make_result(None, errors)
    searcher = _Backtracker(state, prep, time_limit)
    try:
        searcher.visit(0, prep["base_credits"])
    except _TimeUp:
        return _time_up_result("backtrack", time_limit, searcher.nodes)
    return _finish("backtrack", prep, searcher.solutions, searcher.nodes, searcher.start)

def _evaluate_subset(state, prep, combo):
    """從頭驗證單一課程子集合是否可行；可行時回傳總學分，否則回傳 None。"""
    student_id = prep["student_id"]
    max_credits = prep["max_credits"]
    work = _work_state(state)
    credits = prep["base_credits"]
    for course_id in combo:
        new_credits = _try_add(work, student_id, course_id, max_credits)
        if new_credits is None:
            return None
        work.enrollments.add((student_id, course_id))
        credits = new_credits
    if credits < prep["min_credits"]:
        return None
    return credits


def search_brute_force(state, criteria, time_limit=DEFAULT_TIME_LIMIT):
    """以窮舉法找出所有可行課表。

    Input: state、criteria（同 F5 filter_courses）、time_limit（秒，None 不設上限）
    Process: F5 初篩 -> 列舉全部 2^n 個候選子集合 -> 檢查必修與逐門呼叫 F2 驗證
    Output: {ok, data={student_id, solutions, stats}, errors}；solutions 依 course_ids 排序
    Boundary: 無可行解時 ok=True、solutions=[]；逾時回 TIME_LIMIT_EXCEEDED 不附部分結果；
              不修改 state 與 criteria
    """
    prep, errors = _prepare(state, criteria, time_limit)
    if errors:
        return make_result(None, errors)
    candidates, required = prep["candidates"], prep["required"]
    solutions, nodes, start = [], 0, time.perf_counter()
    try:
        for size in range(len(candidates) + 1):
            for combo in itertools.combinations(candidates, size):
                nodes += 1
                if _time_up(start, time_limit):
                    raise _TimeUp
                if not required.issubset(combo):
                    continue
                credits = _evaluate_subset(state, prep, combo)
                if credits is not None:
                    solutions.append(_make_solution(combo, credits))
    except _TimeUp:
        return _time_up_result("brute_force", time_limit, nodes)
    return _finish("brute_force", prep, solutions, nodes, start)
    