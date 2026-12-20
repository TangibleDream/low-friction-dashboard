from datetime import datetime, timedelta
from utils.board_etl import parse_tasks


def test_stormcloud_button_renders_on_dashboard(client):
    test_client, test_file = client
    test_file.write_text("* 12/20 Walk outside #sunny-day #fib:2\n\n# Done\n")

    resp = test_client.get("/")
    assert resp.status_code == 200
    assert 'id="btn-stormcloud"' in resp.get_data(as_text=True)


def test_bad_weather_shift_moves_only_sunny_day_tasks_with_fib_capacity(client):
    test_client, test_file = client
    now = datetime.now()
    today_str = f"{now.month}/{now.day}"
    tomorrow = now + timedelta(days=1)
    tomorrow_str = f"{tomorrow.month}/{tomorrow.day}"
    day_after = now + timedelta(days=2)
    day_after_str = f"{day_after.month}/{day_after.day}"

    # Seed last closed week's completed tasks so daily avg = 7 / 7 = 1.0 (cap = 1.1)
    # No—use 35 total so daily avg = 5.0 (cap = 5.5)
    days_since_sunday = (now.weekday() + 1) % 7
    last_sunday = now.date() - timedelta(days=days_since_sunday)
    last_sun_str = f"{last_sunday.month}/{last_sunday.day}"

    test_file.write_text(
        f"* {today_str} Mow lawn #sunny-day #fib:3\n"
        f"* {today_str} Clean desk #home #fib:2\n"
        f"* {tomorrow_str} Existing tomorrow work #fib:4\n"
        "\n"
        "# Done\n"
        f"x * {last_sun_str} Big sprint #fib:35\n"
    )

    resp = test_client.post("/bad_weather_shift")
    assert resp.status_code == 200
    payload = resp.get_json()
    assert payload["count"] == 1
    assert payload["moved"][0]["title"] == "Mow lawn"
    # Tomorrow already has 4 fib; 4 + 3 = 7 > 5.5 cap -> shifts to day_after
    assert payload["moved"][0]["target_date"] == day_after_str

    parsed = parse_tasks(str(test_file))
    today_titles = [t["title"] for t in parsed["today"]]
    assert "Clean desk" in today_titles
    assert "Mow lawn" not in today_titles
    