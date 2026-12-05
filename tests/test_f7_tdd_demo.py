import pytest

from src.f1_data import add_student, add_course
from src.f7_search import score_schedule


@pytest.mark.normal
def test_score_matches_breakdown(state):
    student = {
        "student_id": "115590001",
        "name": "Test Student",
        "department": "Computer Science"
    }

    course = {
        "course_id": "1150001",
        "name": "Python",
        "credits": 3,
        "category": "elective",
        "teacher": "Teacher A",
        "capacity": 30,
        "room_id": "R101",
        "slots": [{"day": 2, "period": "2"}]
    }

    assert add_student(state, student)["ok"] is True
    assert add_course(state, course)["ok"] is True

    result = score_schedule(
        state,
        "115590001",
        ["1150001"],
        {}
    )

    assert result["ok"] is True
    assert result["errors"] == []

    data = result["data"]

    total_score = data["total_score"]
    breakdown_total = sum(data["breakdown"].values())

    assert total_score == pytest.approx(breakdown_total)