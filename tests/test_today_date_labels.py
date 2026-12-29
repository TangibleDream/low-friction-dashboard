from datetime import datetime, timedelta
import web_app


def test_today_header_and_outlier_time_labels(tmp_path, monkeypatch):
    now = datetime.now()
    today_str = f"{now.month}/{now.day}"
    today_label = now.strftime("%a %m/%d")

    prior_dt = now - timedelta(days=2)
    prior_str = (
        f"{prior_dt.month}/{prior_dt.day}/{prior_dt.strftime('%y')}"
        if prior_dt.year != now.year
        else f"{prior_dt.month}/{prior_dt.day}"
    )
    prior_label = prior_dt.strftime("%a %m/%d")

    task_file = tmp_path / "tasks.txt"
    task_file.write_text(
        f"* {today_str} Untimed Today Task\n"
        f"! {today_str} 14:30 Timed Today Task\n"
        f"* {prior_str} Overdue Untimed Task\n"
        f"! {prior_str} 09:00 Overdue Timed Task\n"
    )

    monkeypatch.setattr(web_app, "TASK_FILE", task_file)
    client = web_app.app.test_client()

    res = client.get("/")
    assert res.status_code == 200
    html = res.get_data(as_text=True)

    # 1. Today's date appears in the schedule header
    assert today_label in html

    # Helper to isolate the HTML for a single table row by task title
    def get_row_html(title: str) -> str:
        marker = f">{title}<"
        idx = html.find(marker)
        if idx == -1:
            idx = html.find(title)
        assert idx != -1, f"Task '{title}' not found in rendered HTML"
        start = html.rfind("<tr", 0, idx)
        end = html.find("</tr>", idx)
        return html[start:end]

    # 2. Untimed today task: no redundant date, shows placeholder dash
    untimed_row = get_row_html("Untimed Today Task")
    assert today_label not in untimed_row.split('data-display-time')[1].split('</td>')[1]
    assert "—" in untimed_row

    # 3. Timed today task: shows specific time, omits today's date in the visible cell
    timed_row = get_row_html("Timed Today Task")
    time_cell = timed_row.split("class=\"time-badge")[1].split("</td>")[0]
    assert "14:30" in time_cell
    assert today_label not in time_cell

    # 4. Overdue untimed task: shows prior date badge
    overdue_untimed_row = get_row_html("Overdue Untimed Task")
    overdue_untimed_cell = overdue_untimed_row.split("class=\"time-badge")[1].split("</td>")[0]
    assert prior_label in overdue_untimed_cell
    assert "bg-danger-subtle" in overdue_untimed_cell

    # 5. Overdue timed task: shows prior date AND specific time in the badge
    overdue_timed_row = get_row_html("Overdue Timed Task")
    overdue_timed_cell = overdue_timed_row.split("class=\"time-badge")[1].split("</td>")[0]
    assert prior_label in overdue_timed_cell
    assert "09:00" in overdue_timed_cell
    