from datetime import datetime
import pytest
import web_app
from utils.board_etl import parse_tasks


@pytest.fixture
def client(tmp_path, monkeypatch):
    test_file = tmp_path / "tasks.txt"
    test_file.write_text("# Done\n")
    monkeypatch.setattr(web_app, "TASK_FILE", test_file)
    web_app.app.config["TESTING"] = True
    with web_app.app.test_client() as c:
        yield c, test_file


def test_add_edit_and_recur_preserves_multiline_materials(client):
    """Materials save as indented '+ ' lines, render on dashboard, edit cleanly, and persist across recurrence."""
    test_client, test_file = client
    now = datetime.now()
    today_iso = now.strftime("%Y-%m-%d")

    materials_text = "Capo on 2nd fret\nMetronome at 76 BPM"
    res = test_client.post(
        "/add_task",
        json={
            "date": today_iso,
            "symbol": "*",
            "description": "Practice Carolan's Draught",
            "tags": ["daily", "fib:2"],
            "motive": "Build clean left-hand shifts",
            "materials": materials_text,
            "subtasks": ["Run measures 1-16"],
        },
    )
    assert res.status_code == 200

    disk_text = test_file.read_text()
    assert "  > Build clean left-hand shifts\n" in disk_text
    assert "  + Capo on 2nd fret\n" in disk_text
    assert "  + Metronome at 76 BPM\n" in disk_text
    assert "  * Run measures 1-16\n" in disk_text

    parsed = parse_tasks(str(test_file))
    task = parsed["today"][0]
    assert task["materials"] == materials_text
    assert task["motive"] == "Build clean left-hand shifts"
    assert task["subtasks"] == ["Run measures 1-16"]

    html = test_client.get("/").get_data(as_text=True)
    assert "Capo on 2nd fret" in html
    assert 'id="addMaterialsCollapse"' in html
    assert 'id="editMaterialsCollapse"' in html

    # Editing materials updates '+ ' lines without disturbing motive or subtasks
    res_edit = test_client.post(
        "/edit_task",
        json={
            "old_raw": task["raw"],
            "date": today_iso,
            "symbol": "*",
            "description": "Practice Carolan's Draught",
            "tags": ["daily", "fib:2"],
            "motive": "Build clean left-hand shifts",
            "materials": "Capo on 2nd fret\nClip-on tuner",
            "subtasks": ["Run measures 1-16"],
        },
    )
    assert res_edit.status_code == 200
    assert "  + Clip-on tuner\n" in test_file.read_text()
    assert "Metronome at 76 BPM" not in test_file.read_text()

    # Completing recurring task carries materials forward to tomorrow's copy
    updated_task = parse_tasks(str(test_file))["today"][0]
    res_done = test_client.post("/complete_task", json={"raw_line": updated_task["raw"]})
    assert res_done.status_code == 200

    parsed_after = parse_tasks(str(test_file))
    assert len(parsed_after["future"]) == 1
    assert parsed_after["future"][0]["materials"] == "Capo on 2nd fret\nClip-on tuner"
    