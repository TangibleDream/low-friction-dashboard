from datetime import datetime
import pytest
import web_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    test_file = tmp_path / "tasks.txt"
    monkeypatch.setattr(web_app, "TASK_FILE", test_file)
    web_app.app.config["TESTING"] = True
    with web_app.app.test_client() as c:
        yield c, test_file


def test_task_mutations_collapse_and_prevent_blank_lines(client):
    """Verify completing, editing, and deleting tasks never introduces or retains blank lines."""
    test_client, test_file = client
    now = datetime.now()
    today_str = f"{now.month}/{now.day}"

    test_file.write_text(
        f"* {today_str} Daily Habit #daily #fib:1\n"
        "\n\n\n"
        f"* {today_str} One-Off Task #fib:2\n"
        "\n\n"
        f"* {today_str} Temp Task #fib:1\n"
        "\n\n# Done\n"
    )

    # Complete recurring task, delete temp task, and edit one-off task
    assert test_client.post("/complete_task", json={"raw_line": f"* {today_str} Daily Habit #daily #fib:1"}).status_code == 200
    assert test_client.post("/delete_task", json={"raw_line": f"* {today_str} Temp Task #fib:1"}).status_code == 200
    assert test_client.post("/edit_task", json={
        "old_raw_line": f"* {today_str} One-Off Task #fib:2",
        "date": now.strftime("%Y-%m-%d"),
        "symbol": "*",
        "description": "Updated One-Off Task",
        "tags": ["fib:2"],
        "subtasks": []
    }).status_code == 200

    lines = test_file.read_text().splitlines()
    assert "" not in lines
    