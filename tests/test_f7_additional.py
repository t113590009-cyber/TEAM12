import pytest
from src.f7_search import score_schedule
from src.f1_data import add_student, add_course


@pytest.mark.error
def test_multiple_invalid_inputs(state):
    result = score_schedule(
        state,
        123,
        [456, "COURSE_MISSING"],
        "invalid",
        weights={"school_days": "high"}
    )

    assert result["ok"] is False
    assert result["data"] is None

    errors = result["errors"]

    assert [e["code"] for e in errors] == [
        "INVALID_FIELD",
        "INVALID_FIELD",
        "NOT_FOUND",
        "INVALID_FIELD",
        "INVALID_FIELD"
    ]

    assert errors[0]["detail"]["field"] == "student_id"
    assert errors[1]["detail"]["field"] == "course_ids"
    assert errors[2]["detail"] == {
        "kind": "course",
        "course_id": "COURSE_MISSING"
    }
    assert errors[3]["detail"]["field"] == "criteria"
    assert errors[4]["detail"]["field"] == "weights"


@pytest.mark.normal
def test_custom_weights_full_preference(state):
    student = {
        "student_id": "115590001",
        "name": "Test Student",
        "department": "Computer Science",
        "credit_limit": 24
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

    criteria = {
        "wanted_courses": ["1150001"],
        "preferred_days": [2]
    }

    weights = {
        "wanted_ratio": 40,
        "preferred_days": 20,
        "school_days": 0,
        "free_gaps": 0,
        "early_morning": 0,
        "compactness": 0,
        "travel_penalty": 0
    }

    result = score_schedule(
        state,
        "115590001",
        ["1150001"],
        criteria,
        weights
    )

    assert result["ok"] is True
    assert result["errors"] == []

    data = result["data"]

    assert data["metrics"]["wanted_count"] == 1
    assert data["metrics"]["preferred_slot_ratio"] == pytest.approx(1.0)
    assert data["total_score"] == pytest.approx(60.0)


@pytest.mark.boundary
def test_negative_travel_time(state):
    student = {
        "student_id": "115590001",
        "name": "Test Student",
        "department": "Computer Science"
    }

    assert add_student(state, student)["ok"] is True

    course1 = {
        "course_id": "1150001",
        "name": "Python",
        "credits": 3,
        "category": "elective",
        "teacher": "Teacher A",
        "capacity": 30,
        "room_id": "R101",
        "slots": [{"day": 2, "period": "2"}]
    }

    course2 = {
        "course_id": "1150002",
        "name": "Math",
        "credits": 3,
        "category": "elective",
        "teacher": "Teacher B",
        "capacity": 30,
        "room_id": "R102",
        "slots": [{"day": 2, "period": "3"}]
    }

    assert add_course(state, course1)["ok"] is True
    assert add_course(state, course2)["ok"] is True

    def bad_travel(a, b):
        return -10

    result = score_schedule(
        state,
        "115590001",
        ["1150001", "1150002"],
        {},
        travel_time_fn=bad_travel
    )

    assert result["ok"] is False
    assert result["data"] is None
    assert len(result["errors"]) == 1

    error = result["errors"][0]

    assert error["code"] == "INVALID_TRAVEL_TIME"
    assert error["detail"]["from_building"] == "一教"
    assert error["detail"]["to_building"] == "二教"
    assert error["detail"]["value"] == -10