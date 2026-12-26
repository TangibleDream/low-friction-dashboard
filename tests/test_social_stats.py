from datetime import datetime
from utils.board_etl import get_monthly_social_stats


def test_monthly_social_stats_counts_unique_days_and_history(tmp_path):
    task_file = tmp_path / "tasks.txt"
    task_file.write_text(
        "# Done\n"
        "x * 11/03 Coffee with Bev\n"
        "x * 11/03 Call with Jen\n"      # same day -> still 1 social day
        "x * 11/15 Dinner with Mike\n"
        "x * 12/02 Walked the cat\n"      # no match
        "x * 12/04 Lunch with Tereza\n"
        "x * 12/10 Met Chad\n"
    )

    stats = get_monthly_social_stats(
        str(task_file),
        contacts=["Bev", "Chad", "David", "Jen", "Mike", "Tereza"],
        reference_dt=datetime(2026, 12, 26),
    )

    assert stats["current_social_days"] == 2
    assert stats["current_total_days"] == 26
    assert stats["current_percentage"] == round((2 / 26) * 100, 1)

    nov = next(m for m in stats["months"] if m["month_key"] == "2026-11")
    assert nov["social_days"] == 2
    assert nov["total_days"] == 30
    assert nov["percentage"] == round((2 / 30) * 100, 1)
    