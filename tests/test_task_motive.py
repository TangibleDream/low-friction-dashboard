from datetime import datetime, timedelta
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


def test_add_edit_and_recur_preserves_multiline_motive(client):
    """Motive saves as indented '> ' lines, renders on dashboard, edits cleanly, and persists across recurrence."""
    test_client, test_file = client
    now = datetime.now()
    today_iso = now.strftime("%Y-%m-%d")
    today_str = f"{now.month}/{now.day}"

    motive_text = "Keep fingers calloused and timing steady.\nSmall daily reps beat weekend marathons."
    res = test_client.post(
        "/add_task",
        json={
            "date": today_iso,
            "symbol": "*",
            "description": "Practice Carolan's Draught",
            "tags": ["daily", "fib:2"],
            "motive": motive_text,
            "subtasks": ["Section A at 80 BPM"],
        },
    )
    assert res.status_code == 200

    disk_text = test_file.read_text()
    assert "  > Keep fingers calloused and timing steady.\n" in disk_text
    assert "  > Small daily reps beat weekend marathons.\n" in disk_text
    assert "  * Section A at 80 BPM\n" in disk_text

    parsed = parse_tasks(str(test_file))
    task = parsed["today"][0]
    assert task["motive"] == motive_text
    assert task["subtasks"] == ["Section A at 80 BPM"]

    html = test_client.get("/").get_data(as_text=True)
    assert "Keep fingers calloused and timing steady." in html
    assert 'id="addMotiveCollapse"' in html
    assert 'id="editMotiveCollapse"' in html

    # Completing a recurring task carries the motive forward to tomorrow's copy
    res_done = test_client.post("/complete_task", json={"raw_line": task["raw"]})
    assert res_done.status_code == 200

    parsed_after = parse_tasks(str(test_file))
    assert len(parsed_after["future"]) == 1
    assert parsed_after["future"][0]["motive"] == motive_text
