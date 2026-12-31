from datetime import datetime, timedelta
import pytest
import web_app
from conftest import fmt_date


@pytest.fixture
def client(tmp_path, monkeypatch):
    test_file = tmp_path / "tasks.txt"
    monkeypatch.setattr(web_app, "TASK_FILE", test_file)
    web_app.app.config["TESTING"] = True
    with web_app.app.test_client() as c:
        yield c, test_file


def test_weigh_in_renders_disabled_done_and_records_weight_as_subtask(client):
    """Weigh in renders an 'add weight' input with Done disabled until populated, then archives weight as subtask."""
    test_client, test_file = client
    now = datetime.now()
    today_str = f"{now.month}/{now.day}"
    tomorrow = now + timedelta(days=1)
    tomorrow_str = (
        f"{tomorrow.month}/{tomorrow.day}/{str(tomorrow.year)[-2:]}"
        if tomorrow.year != now.year
        else fmt_date(tomorrow)
    )

    raw_line = f"* {today_str} Weigh in #daily #fib:1 #focus"
    test_file.write_text(f"{raw_line}\n# Done\n")

    html = test_client.get("/").get_data(as_text=True)
    assert 'placeholder="add weight"' in html
    assert 'class="btn btn-dark text-success border-success btn-complete-task"' in html
    assert "disabled" in html

    res = test_client.post(
        "/complete_task",
        json={"raw_line": raw_line, "subtask_entry": "194.8"},
    )
    assert res.status_code == 200

    content = test_file.read_text()
    assert f"* {tomorrow_str} Weigh in #daily #fib:1" in content
    assert f"x * {today_str} Weigh in #daily #fib:1\nx * 194.8\n" in content
    