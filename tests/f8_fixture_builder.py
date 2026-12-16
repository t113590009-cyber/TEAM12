"""F8 候選課程測試資料產生器（組員 B）。

用法（在專案根目錄）：python tests/f8_fixture_builder.py
以固定亂數種子產生 8、12、16 門候選課程，寫到 tests/fixtures/f8/n08、n12、n16。
"""
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.common.state import State  # noqa: E402
from src.f1_data import add_course, add_room, add_student  # noqa: E402
from src.f6_storage import save_all  # noqa: E402

SEED = 20261210
SIZES = (8, 12, 16)
STUDENT_ID = "115590001"
ROOMS = (("R101", "一教", 20), ("R102", "一教", 40), ("R103", "二教", 60),
         ("R104", "二教", 80), ("R105", "二教", 100))
PERIODS = "123456789abc"
MAX_ATTEMPTS = 500


def _random_course(rng, index):
    """Input: 亂數產生器、課程序號。Process: 依固定順序抽學分、星期、起始節次、教室。
    Output: 課程 dict（連續節次、同一天）。Boundary: 抽取順序不可更動，否則同種子資料會改變。"""
    credits = rng.choice([1, 2, 3])
    day = rng.randint(1, 5)
    start = rng.randint(0, len(PERIODS) - credits)
    room_id, _, room_capacity = rng.choice(ROOMS)
    return {"course_id": str(1150001 + index), "name": f"F8課程{index + 1:02d}",
            "credits": credits, "category": "elective", "teacher": f"教師{index % 6}",
            "capacity": min(30, room_capacity), "room_id": room_id,
            "slots": [{"day": day, "period": PERIODS[start + k]} for k in range(credits)]}


def _add_course_without_conflict(state, rng, index):
    """Input: state、亂數產生器、課程序號。Process: 重抽直到 F1 add_course 接受（不衝教室）。
    Output: 無。Boundary: 超過 MAX_ATTEMPTS 次仍失敗拋 RuntimeError。"""
    for _ in range(MAX_ATTEMPTS):
        if add_course(state, _random_course(rng, index))["ok"]:
            return
    raise RuntimeError("找不到不衝堂的教室與時段")


def _base_state():
    """Input: 無。Process: 建立 5 間教室與 1 名學生（學分上限 24）。Output: State。"""
    state = State()
    for room_id, building, capacity in ROOMS:
        add_room(state, {"room_id": room_id, "building": building, "capacity": capacity})
    add_student(state, {"student_id": STUDENT_ID, "name": "學生1",
                        "department": "資工三甲", "credit_limit": 24})
    return state


def build_f8_state(size, seed=SEED):
    """Input: 候選課程數 size（正整數）、亂數種子。
    Process: 同一種子依序產生課程，所以小規模資料是大規模資料的前綴。
    Output: State（學生沒有選課，所有課程都是候選課程）。
    Boundary: size 不是正整數（含 bool、float、字串）拋 ValueError。"""
    if type(size) is not int or size < 1:
        raise ValueError("size 必須是正整數")
    rng = random.Random(seed)
    state = _base_state()
    for index in range(size):
        _add_course_without_conflict(state, rng, index)
    return state


def build_f8_criteria(size):
    """Input: 候選課程數。Process: 固定條件（學分 8～12、偏好星期二四、希望課程三門）。
    Output: F5 格式的 criteria dict。Boundary: size 至少 6，才含第 6 門希望課程。"""
    ids = [str(1150001 + i) for i in range(size)]
    return {"student_id": STUDENT_ID, "wanted_courses": [ids[0], ids[2], ids[5]],
            "required_courses": [], "min_credits": 8, "max_credits": 12,
            "blocked_slots": [], "preferred_days": [2, 4]}


def write_f8_fixtures(out_dir):
    """Input: 輸出資料夾。Process: 每個規模存成五個 JSON（經 F6 save_all）加 criteria.json。
    Output: 三個子資料夾路徑。Boundary: 資料夾不存在會建立。"""
    out = Path(out_dir)
    for size in SIZES:
        folder = out / f"n{size:02d}"
        save_all(build_f8_state(size), str(folder))
        with open(folder / "criteria.json", "w", encoding="utf-8") as handle:
            json.dump(build_f8_criteria(size), handle, ensure_ascii=False, indent=2, sort_keys=True)
            handle.write("\n")
    return [out / f"n{size:02d}" for size in SIZES]


if __name__ == "__main__":
    for path in write_f8_fixtures(ROOT / "tests" / "fixtures" / "f8"):
        print("已產生", path.relative_to(ROOT))
