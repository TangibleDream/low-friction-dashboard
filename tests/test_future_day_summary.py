from datetime import datetime, timedelta
import pytest
import re
import web_app
from utils.board_etl import parse_tasks


@pytest.fixture
def client(tmp_path, monkeypatch):
    test_file = tmp_path / "tasks.txt"
    monkeypatch.setattr(web_app, "TASK_FILE", test_file)
    web_app.app.config["TESTING"] = True
    with web_app.app.test_client() as c:
        yield c, test_file


def _fmt_future(dt):
    now = datetime.now()
    if dt.year != now.year:
        return f"{dt.month}/{dt.day}/{str(dt.year)[-2:]}"
    return f"{dt.month}/{dt.day}"


def test_future_first_task_of_day_flags_and_sums_fibonacci(client):
    """First task of each future day gets is_first_of_day=True and day_total_fib summed across that day."""
    test_client, test_file = client
    now = datetime.now()
    day_1 = now + timedelta(days=2)
    day_2 = now + timedelta(days=5)

    d1_str = _fmt_future(day_1)
    d2_str = _fmt_future(day_2)

    test_file.write_text(
        f"* {d1_str} 09:00 Morning Architecture Review #fib:3\n"
        f"* {d1_str} 14:00 Afternoon Code Cleanup #fib:5\n"
        f"* {d1_str} Unscored Errand\n"
        f"* {d2_str} Second Future Day Opener #fib:2\n"
        f"* {d2_str} Second Future Day Followup #fib:1\n"
        "# Done\n"
    )

    data = parse_tasks(str(test_file))
    future = data["future"]
    assert len(future) == 5

    # Day 1: 3 tasks totaling 8 fib points; only index 0 is marked first of day
    assert future[0]["is_first_of_day"] is True
    assert future[0]["day_total_fib"] == 8
    assert future[1]["is_first_of_day"] is False
    assert future[2]["is_first_of_day"] is False

    # Day 2 (spans into the collapsed [3:] section): 2 tasks totaling 3 fib points; index 3 is first of day
    assert future[3]["is_first_of_day"] is True
    assert future[3]["day_total_fib"] == 3
    assert future[4]["is_first_of_day"] is False

    # Verify rendered HTML includes the Day Total badges and significance border for first tasks
    html = test_client.get("/").get_data(as_text=True)
    assert "⚡ Day Total: 8" in html
    assert "⚡ Day Total: 3" in html
    body_only = html.split("</body>")[0].split("</script>")[-1]
    no_scripts = re.sub(r"<script\b[^>]*>.*?</script>", "", html, flags=re.DOTALL)
    assert no_scripts.count("⚡ Day Total:") == 2
