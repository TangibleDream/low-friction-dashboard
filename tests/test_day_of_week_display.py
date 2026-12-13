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


def test_current_and_future_tasks_display_day_of_week(client):
    """Both today and future tasks format display_time as 'ddd M/D' (e.g., 'Sun 12/13')."""
    test_client, test_file = client
    now = datetime.now()
    future_dt = now + timedelta(days=3)

    today_str = f"{now.month}/{now.day}"
    future_str = (
        f"{future_dt.month}/{future_dt.day}/{str(future_dt.year)[-2:]}"
        if future_dt.year != now.year
        else f"{future_dt.month}/{future_dt.day}"
    )

    expected_today_display = f"{now.strftime('%a')} {today_str}"
    expected_future_display = f"{future_dt.strftime('%a')} {future_str}"

    test_file.write_text(
        f"* {today_str} Practice Mandolin #fib:2\n"
        f"* {future_str} Dentist Appointment #fib:1\n"
        "# Done\n"
    )

    parsed = parse_tasks(str(test_file))
    assert parsed["today"][0]["display_time"] == expected_today_display
    assert parsed["future"][0]["display_time"] == expected_future_display

    html = test_client.get("/").get_data(as_text=True)
    assert expected_today_display in html
    assert expected_future_display in html
    