from datetime import datetime, timedelta
import web_app


def _fmt_date(dt: datetime) -> str:
    if dt.year != datetime.now().year:
        return f"{dt.month}/{dt.day}/{dt.strftime('%y')}"
    return f"{dt.month}/{dt.day}"


def test_get_historical_weights_sorted_newest_first(tmp_path):
    now = datetime.now()
    d_old = now - timedelta(days=3)
    d_mid = now - timedelta(days=1)
    d_new = now

    task_file = tmp_path / "tasks.txt"
    task_file.write_text(
        f"* {_fmt_date(d_new)} Resynch Calendar\n"
        "\n"
        "# Done\n"
        f"x {_fmt_date(d_old)} Weigh in\n"
        "  * 196.7\n"
        f"x {_fmt_date(d_new)} Weigh in 194.3\n"
        f"x {_fmt_date(d_mid)} Weigh in\n"
        "  ✓ 195.4\n"
    )

    weights = web_app.get_historical_weights(str(task_file))
    assert weights == [
        {"date": _fmt_date(d_new), "weight": "194.3"},
        {"date": _fmt_date(d_mid), "weight": "195.4"},
        {"date": _fmt_date(d_old), "weight": "196.7"},
    ]


def test_resynch_calendar_renders_weight_table_and_refreshes_on_complete(tmp_path, monkeypatch):
    now = datetime.now()
    d1 = now - timedelta(days=2)
    d2 = now - timedelta(days=1)
    today_str = _fmt_date(now)

    task_file = tmp_path / "tasks.txt"
    task_file.write_text(
        f"* {today_str} Resynch Calendar\n"
        f"* {today_str} Weigh in\n"
        "\n"
        "# Done\n"
        f"x {_fmt_date(d2)} Weigh in\n"
        "  * 195.2\n"
        f"x {_fmt_date(d1)} Weigh in\n"
        "  * 196.0\n"
    )

    monkeypatch.setattr(web_app, "TASK_FILE", task_file)
    client = web_app.app.test_client()

    # 1. Initial render shows the widget, dialer defaulting to 2, and prior weights newest-first
    res = client.get("/")
    assert res.status_code == 200
    html = res.get_data(as_text=True)

    assert "resynch-stats-table" in html
    assert 'class="form-control bg-dark text-info border-secondary text-center fw-bold py-0 px-1 resynch-rows-input"' in html
    assert 'value="2"' in html
    assert html.index("195.2") < html.index("196.0")

    # 2. Complete today's Weigh in task with a new weight
    comp_res = client.post(
        "/complete_task",
        json={"raw_line": f"* {today_str} Weigh in", "subtask_entry": "194.1"},
    )
    assert comp_res.status_code == 200

    # 3. /partial (what SSE triggers) now shows 194.1 at the top of the table
    partial_res = client.get("/partial")
    assert partial_res.status_code == 200
    partial_html = partial_res.get_data(as_text=True)

    assert "194.1" in partial_html
    print(task_file.read_text())
    assert partial_html.index("194.1") < partial_html.index("195.2")
