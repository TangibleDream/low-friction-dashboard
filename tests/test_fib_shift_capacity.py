from datetime import datetime, timedelta
import pytest
import web_app
from utils.board_etl import parse_tasks


@pytest.fixture
def client(tmp_path, monkeypatch):
    test_file = tmp_path / "tasks.txt"
    monkeypatch.setattr(web_app, "TASK_FILE", test_file)
    web_app.app.config["TESTING"] = True
    with web_app.app.test_client() as c:
        yield c, test_file


def _last_closed_week_dates():
    today = datetime.now().date()
    days_since_sunday = (today.weekday() + 1) % 7
    last_sunday = today - timedelta(days=days_since_sunday)
    return [last_sunday - timedelta(days=i) for i in range(7)]


def test_shift_moves_to_tomorrow_when_under_fib_cap(client):
    """When tomorrow has enough capacity below (last_week_avg * 1.1), task moves 1 day to tomorrow."""
    test_client, test_file = client
    now = datetime.now()
    today = now.date()
    tomorrow = today + timedelta(days=1)

    # 14 pts completed last week -> daily avg = 2.0 -> 110% cap = 2.2 pts/day
    week_days = _last_closed_week_dates()
    done_lines = [f"x {week_days[0].month}/{week_days[0].day} Completed Big Task #fib:14"]

    today_task = f"* {today.month}/{today.day} Write Unit Tests #fib:2"
    test_file.write_text(f"{today_task}\n# Done\n" + "\n".join(done_lines) + "\n")

    res = test_client.post("/shift_task", json={"raw_line": today_task})
    assert res.status_code == 200
    payload = res.get_json()

    assert payload["days_moved"] == 1
    assert payload["message"] == "The task was moved to tomorrow"
    assert f"* {tomorrow.month}/{tomorrow.day} Write Unit Tests #fib:2" in test_file.read_text()


def test_shift_skips_overloaded_days_until_capacity_fits(client):
    """When tomorrow and day+2 would exceed (last_week_avg * 1.1), task pushes to day+3."""
    test_client, test_file = client
    now = datetime.now()
    today = now.date()
    day_1 = today + timedelta(days=1)
    day_2 = today + timedelta(days=2)
    day_3 = today + timedelta(days=3)

    # 28 pts completed last week -> daily avg = 4.0 -> 110% cap = 4.4 pts/day
    week_days = _last_closed_week_dates()
    done_lines = [f"x {week_days[0].month}/{week_days[0].day} Last Week Sprint #fib:28"]

    # Shifting a 3-pt task:
    # day_1 has 2 pts (2 + 3 = 5 > 4.4 -> skip)
    # day_2 has 3 pts (3 + 3 = 6 > 4.4 -> skip)
    # day_3 has 1 pt  (1 + 3 = 4 <= 4.4 -> fits!)
    today_task = f"* {today.month}/{today.day} Refactor Parser #fib:3"
    existing_future = [
        f"* {day_1.month}/{day_1.day} Existing Day 1 #fib:2",
        f"* {day_2.month}/{day_2.day} Existing Day 2 #fib:3",
        f"* {day_3.month}/{day_3.day} Existing Day 3 #fib:1",
    ]

    test_file.write_text(
        "\n".join([today_task] + existing_future + ["# Done"] + done_lines) + "\n"
    )

    res = test_client.post("/shift_task", json={"raw_line": today_task})
    assert res.status_code == 200
    payload = res.get_json()

    expected_date_str = (
        f"{day_3.month}/{day_3.day}/{str(day_3.year)[-2:]}"
        if day_3.year != today.year
        else f"{day_3.month}/{day_3.day}"
    )

    assert payload["days_moved"] == 3
    assert payload["target_date"] == expected_date_str
    assert payload["message"] == f"The task was moved 3 days forward to {expected_date_str}"
    assert f"* {expected_date_str} Refactor Parser #fib:3" in test_file.read_text()

    # Verify ribbon container exists in rendered HTML
    html = test_client.get("/").get_data(as_text=True)
    assert 'id="shift-ribbon"' in html
    