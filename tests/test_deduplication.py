from datetime import datetime, timedelta
import pytest
import web_app
from utils.board_etl import complete_task, delete_line, normalize_task_lines, uncomplete_task


@pytest.fixture
def client(tmp_path, monkeypatch):
    test_file = tmp_path / "tasks.txt"
    monkeypatch.setattr(web_app, "TASK_FILE", test_file)
    web_app.app.config["TESTING"] = True
    with web_app.app.test_client() as client:
        yield client, test_file


def test_normalize_task_lines_deduplicates_active_blocks_and_preserves_done():
    """Active duplicate task blocks (and their subtasks) collapse to one; # Done history stays intact."""
    lines = [
        "* 12/1 Draw a Doodle #daily #fib:1",
        "  * Use fountain pen",
        "* 12/1 Draw a Doodle #daily #fib:1 #focus",
        "  * Use fountain pen",
        "* 12/1 Distinct Task #fib:2",
        "# Done",
        "x * 11/30 Draw a Doodle #daily #fib:1",
        "x * 11/29 Draw a Doodle #daily #fib:1",
    ]

    result = normalize_task_lines(lines)

    assert result == [
        "* 12/1 Draw a Doodle #daily #fib:1",
        "  * Use fountain pen",
        "* 12/1 Distinct Task #fib:2",
        "# Done",
        "x * 11/30 Draw a Doodle #daily #fib:1",
        "x * 11/29 Draw a Doodle #daily #fib:1",
    ]


def test_complete_and_uncomplete_recurring_task_does_not_double(client):
    """Completing a #daily task and clicking Undo removes the auto-spawned tomorrow copy."""
    test_client, test_file = client
    now = datetime.now()
    today_str = f"{now.month}/{now.day}"
    tomorrow = now + timedelta(days=1)
    tomorrow_str = f"{tomorrow.month}/{tomorrow.day}"

    original_line = f"* {today_str} Draw a Doodle #daily #fib:1"
    test_file.write_text(f"{original_line}\n# Done\n")

    # 1. Complete the daily task -> spawns tomorrow's copy and archives today's
    res_complete = test_client.post("/complete_task", json={"raw_line": original_line})
    assert res_complete.status_code == 200
    after_complete = test_file.read_text().splitlines()
    assert f"* {tomorrow_str} Draw a Doodle #daily #fib:1" in after_complete

    # 2. Undo the completion -> restores today's task and removes the auto-spawned tomorrow copy
    res_undo = test_client.post("/uncomplete_task", json={"item": original_line})
    assert res_undo.status_code == 200

    final_lines = test_file.read_text().splitlines()
    active_section = final_lines[: final_lines.index("# Done")]

    assert active_section == [original_line]
    assert f"* {tomorrow_str} Draw a Doodle #daily #fib:1" not in active_section


def test_double_complete_request_does_not_spawn_duplicate_tomorrow(tmp_path):
    """If /complete_task fires twice for the same recurring task, only one next-day task exists."""
    test_file = tmp_path / "tasks.txt"
    now = datetime.now()
    today_str = f"{now.month}/{now.day}"
    tomorrow = now + timedelta(days=1)
    tomorrow_str = f"{tomorrow.month}/{tomorrow.day}"

    raw_line = f"* {today_str} Draw a Doodle #daily #fib:1"
    test_file.write_text(f"{raw_line}\n# Done\n")

    complete_task(str(test_file), raw_line)
    complete_task(str(test_file), raw_line)

    lines = test_file.read_text().splitlines()
    active_section = lines[: lines.index("# Done")]
    assert active_section.count(f"* {tomorrow_str} Draw a Doodle #daily #fib:1") == 1


def test_delete_and_edit_only_affect_first_match_if_duplicates_exist(client):
    """If pre-existing duplicates exist on disk, delete_line removes one and edit_task modifies one."""
    test_client, test_file = client
    now = datetime.now()
    today_str = f"{now.month}/{now.day}"

    dup_line = f"* {today_str} Duplicate Entry #fib:1"
    test_file.write_text(f"{dup_line}\n{dup_line}\n# Done\n")

    # Editing first match updates one and leaves the other untouched (unless deduplicated)
    res = test_client.post(
        "/edit_task",
        json={
            "old_raw": dup_line,
            "date": now.strftime("%Y-%m-%d"),
            "symbol": "*",
            "description": "Renamed First Entry",
            "tags": ["fib:1"],
            "subtasks": [],
        },
    )
    assert res.status_code == 200

    lines = test_file.read_text().splitlines()
    assert f"* {today_str} Renamed First Entry #fib:1" in lines
    assert dup_line in lines

    # Deleting a pre-existing pair removes only one copy before normalization
    test_file.write_text(f"{dup_line}\n{dup_line}\n# Done\n")
    # Note: normalize_task_lines inside delete_line will collapse any remaining duplicates cleanly
    delete_line(str(test_file), dup_line)
    after_delete = test_file.read_text().splitlines()
    assert after_delete.count(dup_line) == 1
