from main import (build_menus, do_f7_placeholder, load_state, main,
                  save_state)
from src.f1_data import add_course, add_student


def put_student(state):
    result = add_student(state, {"student_id": "115590001", "name": "陳小明",
                                 "department": "資工三甲"})
    assert result["ok"], result["errors"]


def put_course(state):
    result = add_course(state, {
        "course_id": "1150001", "name": "微積分", "credits": 3,
        "category": "elective", "teacher": "王大明", "capacity": 30,
        "room_id": "R101", "slots": [{"day": 2, "period": "3"}]})
    assert result["ok"], result["errors"]


def test_load_state_missing_folder_gives_empty_state(tmp_path, capsys):
    state = load_state(str(tmp_path / "no_data"))
    assert state.courses == {} and state.students == {}
    assert "找不到 courses.json" in capsys.readouterr().out


def test_save_then_load_round_trip(state, tmp_path):
    put_student(state)
    put_course(state)
    save_state(state, str(tmp_path))
    loaded = load_state(str(tmp_path))
    assert "115590001" in loaded.students
    assert "1150001" in loaded.courses


def test_save_state_reports_success(state, tmp_path, capsys):
    save_state(state, str(tmp_path))
    assert "資料已存檔" in capsys.readouterr().out
    assert (tmp_path / "courses.json").exists()


def test_f7_placeholder_says_in_development(state, capsys):
    do_f7_placeholder(state)
    assert "開發中" in capsys.readouterr().out


def test_menu_has_f7_entry():
    labels = [label for label, _ in build_menus()]
    assert any("F7" in label for label in labels)


def test_main_saves_on_exit(tmp_path, monkeypatch):
    monkeypatch.setattr("builtins.input", lambda _: "0")
    main(str(tmp_path))
    assert (tmp_path / "rooms.json").exists()


def test_main_keeps_existing_data(state, tmp_path, monkeypatch):
    put_student(state)
    save_state(state, str(tmp_path))
    monkeypatch.setattr("builtins.input", lambda _: "0")
    main(str(tmp_path))
    assert "115590001" in load_state(str(tmp_path)).students