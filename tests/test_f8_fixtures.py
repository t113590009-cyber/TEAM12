"""F8 候選課程測試資料（8、12、16 門）的驗證（組員 B，分支 feature/F8-data）。

產生器 tests/f8_fixture_builder.py 以固定亂數種子產生資料；本檔確認：
資料可被 F6 載入、與 F1 規則一致、可重現、規模正確，且已提交的檔案與產生器輸出一致。
"""
import itertools
from pathlib import Path

import pytest

from f8_fixture_builder import (SEED, SIZES, STUDENT_ID, build_f8_criteria,
                                build_f8_state, write_f8_fixtures)
from src.common.periods import slots_overlap
from src.f5_filter import filter_courses
from src.f6_storage import load_all

FIXTURE_ROOT = Path(__file__).parent / "fixtures" / "f8"


def _folder(size):
    return FIXTURE_ROOT / f"n{size:02d}"


def _courses(state):
    return [state.courses[cid] for cid in sorted(state.courses)]


def _overlap(course_a, course_b):
    return any(slots_overlap(a, b) for a in course_a["slots"] for b in course_b["slots"])


# ---------------------------------------------------------------- normal

@pytest.mark.normal
@pytest.mark.parametrize("size", SIZES)
def test_f8_builds_requested_number_of_active_courses(size):
    state = build_f8_state(size)
    assert len(state.courses) == size
    assert all(c["status"] == "active" for c in state.courses.values())


@pytest.mark.normal
@pytest.mark.parametrize("size", SIZES)
def test_f8_student_has_no_enrollments_so_all_courses_are_candidates(size):
    state = build_f8_state(size)
    assert STUDENT_ID in state.students
    assert state.enrollments == set()
    result = filter_courses(state, build_f8_criteria(size))
    assert result["ok"] is True, result["errors"]
    assert len(result["data"]["candidates"]) == size


@pytest.mark.normal
@pytest.mark.parametrize("size", SIZES)
def test_f8_committed_fixture_loads_with_f6(size):
    result = load_all(str(_folder(size)))
    assert result["ok"] is True, result["errors"]
    assert result["data"] == build_f8_state(size)


@pytest.mark.normal
def test_f8_smaller_sets_are_prefixes_of_larger_sets():
    small, mid, large = (_courses(build_f8_state(n)) for n in SIZES)
    assert mid[:len(small)] == small
    assert large[:len(mid)] == mid


@pytest.mark.normal
def test_f8_committed_files_match_builder_output(tmp_path):
    write_f8_fixtures(tmp_path)
    for size in SIZES:
        name = f"n{size:02d}"
        for path in sorted((tmp_path / name).iterdir()):
            committed = FIXTURE_ROOT / name / path.name
            assert committed.read_bytes() == path.read_bytes(), f"{name}/{path.name} 與產生器輸出不同"


# ---------------------------------------------------------------- boundary

@pytest.mark.boundary
def test_f8_same_seed_gives_identical_data():
    assert build_f8_state(16, SEED) == build_f8_state(16, SEED)


@pytest.mark.boundary
def test_f8_different_seed_gives_different_data():
    assert build_f8_state(16, SEED) != build_f8_state(16, SEED + 1)


@pytest.mark.boundary
@pytest.mark.parametrize("size", SIZES)
def test_f8_no_room_conflict_between_courses(size):
    for first, second in itertools.combinations(_courses(build_f8_state(size)), 2):
        if first["room_id"] == second["room_id"]:
            assert not _overlap(first, second), (first["course_id"], second["course_id"])


@pytest.mark.boundary
@pytest.mark.parametrize("size", SIZES)
def test_f8_has_student_conflicts_and_feasible_schedules(size):
    """資料要同時有衝堂（回溯才有剪枝空間）與可行課表（解集合不為空）。"""
    state = build_f8_state(size)
    courses = _courses(state)
    assert any(_overlap(a, b) for a, b in itertools.combinations(courses, 2))
    criteria = build_f8_criteria(size)
    feasible = 0
    for count in range(1, size + 1):
        for combo in itertools.combinations(courses, count):
            credits = sum(c["credits"] for c in combo)
            if not criteria["min_credits"] <= credits <= criteria["max_credits"]:
                continue
            if not any(_overlap(a, b) for a, b in itertools.combinations(combo, 2)):
                feasible += 1
    assert feasible > 0


@pytest.mark.boundary
@pytest.mark.parametrize("size", SIZES)
def test_f8_criteria_refers_only_to_existing_courses(size):
    state = build_f8_state(size)
    criteria = build_f8_criteria(size)
    assert criteria["student_id"] == STUDENT_ID
    assert set(criteria["wanted_courses"]) <= set(state.courses)
    assert criteria["min_credits"] <= criteria["max_credits"] <= state.students[STUDENT_ID]["credit_limit"]


# ---------------------------------------------------------------- error

@pytest.mark.error
@pytest.mark.parametrize("bad_size", [0, -8, 3.5, "8", True, None])
def test_f8_rejects_invalid_size(bad_size):
    with pytest.raises(ValueError):
        build_f8_state(bad_size)
