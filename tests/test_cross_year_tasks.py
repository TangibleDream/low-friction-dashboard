from datetime import datetime, timedelta
import pytest
import web_app
from unittest.mock import patch
from utils.board_etl import complete_task, parse_tasks


@pytest.fixture
def client(tmp_path, monkeypatch):
    test_file = tmp_path / "tasks.txt"
    test_file.write_text("# Done\n")
    monkeypatch.setattr(web_app, "TASK_FILE", test_file)
    web_app.app.config["TESTING"] = True
    with web_app.app.test_client() as c:
        yield c, test_file

def test_add_and_parse_next_year_task_lands_in_future_sorted_chronologically(client):
    """Scheduling a task for next year (e.g., Jan 27, 2027) must write /27, route to future, and sort after Dec."""
    test_client, test_file = client
    now = datetime.now()
    next_year = now.year + 1

    # Add a next-year January task first, then a current-year December task
    res_jan = test_client.post(
        "/add_task",
        json={
            "date": f"{next_year}-01-27",
            "symbol": "!",
            "description": "Dentist Appointment",
            "tags": ["health"],
            "subtasks": [],
        },
    )
    assert res_jan.status_code == 200

    future_this_year = (now + timedelta(days=2)).strftime("%Y-%m-%d")
    res_dec = test_client.post(
        "/add_task",
        json={
            "date": future_this_year,
            "symbol": "*",
            "description": "Year-End Review",
            "tags": [],
            "subtasks": [],
        },
    )
    assert res_dec.status_code == 200

    raw_text = test_file.read_text()
    assert f"! 1/27/{str(next_year)[-2:]} Dentist Appointment #health" in raw_text

    parsed = parse_tasks(str(test_file))
    today_titles = [t["title"] for t in parsed["today"]]
    future_titles = [t["title"] for t in parsed["future"]]

    assert "Dentist Appointment" not in today_titles
    assert future_titles == ["Year-End Review", "Dentist Appointment"]

def test_xdays_recurrence_rolls_over_new_year(tmp_path):
    """Completing an #X-days task near year-end appends /YY and schedules into data['future']."""
    test_file = tmp_path / "tasks.txt"
    dec_dt = datetime(2026, 12, 20, 10, 0)
    raw_line = "* 12/20 Start Adderall Procurement Process #24-days #fib:5"
    test_file.write_text(f"{raw_line}\n# Done\n")

    with patch("utils.board_etl.datetime") as mock_dt:
        mock_dt.now.return_value = dec_dt
        mock_dt.side_effect = lambda *args, **kwargs: datetime(*args, **kwargs)

        complete_task(str(test_file), raw_line)

        content = test_file.read_text()
        assert "* 1/13/27 Start Adderall Procurement Process #24-days #fib:5" in content

        parsed = parse_tasks(str(test_file))
        assert len(parsed["today"]) == 0
        assert len(parsed["future"]) == 1
        assert parsed["future"][0]["parsed_date"].year == 2027
        assert parsed["future"][0]["parsed_date"].month == 1
        assert parsed["future"][0]["parsed_date"].day == 13
