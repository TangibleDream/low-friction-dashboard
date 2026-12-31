from datetime import datetime, timedelta
from utils.board_etl import parse_tasks, make_line_today


def test_future_tasks_sorted_chronologically_by_date_and_time(tmp_path):
    """Verify future tasks sort by date ascending, then time ascending, then priority/#ord."""
    now = datetime.now()
    in_1_day = now + timedelta(days=1)
    in_2_days = now + timedelta(days=2)
    in_5_days = now + timedelta(days=5)

    def fmt_date(dt: datetime) -> str:
        if dt.year != now.year:
            return f"{dt.month}/{dt.day}/{dt.strftime('%y')}"
        return f"{dt.month}/{dt.day}"

    d1 = fmt_date(in_1_day)
    d2 = fmt_date(in_2_days)
    d5 = fmt_date(in_5_days)

    task_file = tmp_path / "tasks.txt"
    task_file.write_text(
        f"* {d5} Far Future Low Ord #ord:100\n"
        f"* {d1} Tomorrow Untimed Priority #priority #ord:200\n"
        f"* {d2} Two Days Out #ord:150\n"
        f"* {d1} 16:00 Tomorrow Afternoon #ord:859\n"
        f"* {d1} 09:30 Tomorrow Morning #ord:900\n"
        f"* {d1} Tomorrow Untimed Regular #ord:300\n"
    )

    data = parse_tasks(str(task_file))
    titles = [t["title"] for t in data["future"]]

    assert titles == [
        "Tomorrow Morning",
        "Tomorrow Afternoon",
        "Tomorrow Untimed Priority",
        "Tomorrow Untimed Regular",
        "Two Days Out",
        "Far Future Low Ord",
    ]

def test_make_line_today_strips_future_year_suffix():
    now = datetime.now()
    expected = f"* {now.month}/{now.day} New Year Task"
    assert make_line_today("* 1/5/27 New Year Task") == expected
    assert make_line_today("* 1/5/2027 New Year Task") == expected