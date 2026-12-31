"""F6 存檔前備份損毀檔（組員 B）。"""
import pytest

from src.common.state import State
from src.f6_storage import save_all


@pytest.mark.normal
def test_save_backs_up_broken_file(tmp_path):
    (tmp_path / "rooms.json").write_bytes(b"{broken")
    result = save_all(State(), tmp_path)
    assert result["ok"] is True
    assert (tmp_path / "rooms.json.bak").read_bytes() == b"{broken"


@pytest.mark.boundary
def test_save_valid_files_makes_no_backup(tmp_path):
    save_all(State(), tmp_path)
    save_all(State(), tmp_path)
    assert list(tmp_path.glob("*.bak")) == []


@pytest.mark.error
def test_save_keeps_original_when_backup_fails(tmp_path):
    (tmp_path / "rooms.json").write_bytes(b"{broken")
    (tmp_path / "rooms.json.bak").mkdir()
    result = save_all(State(), tmp_path)
    assert result["ok"] is False
    assert result["errors"][0]["detail"]["reason"] == "BACKUP_FAILED"
    assert (tmp_path / "rooms.json").read_bytes() == b"{broken"
