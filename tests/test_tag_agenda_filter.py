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


def test_active_tags_collected_and_agenda_markup_rendered(client):
    """Active tags from current and future tasks populate the filter dropdown and agenda container."""
    test_client, test_file = client
    now = datetime.now()
    future_dt = now + timedelta(days=4)

    today_str = f"{now.month}/{now.day}"
    future_str = (
        f"{future_dt.month}/{future_dt.day}/{str(future_dt.year)[-2:]}"
        if future_dt.year != now.year
        else f"{future_dt.month}/{future_dt.day}"
    )

    test_file.write_text(
        f"* {today_str} Practice Mandolin #music #daily #fib:2 #focus\n"
        f"* {future_str} Call Vet #errands #fib:1\n"
        "# Done\n"
        f"x * {today_str} Old Archived Task #archived_only\n"
    )

    parsed = parse_tasks(str(test_file))
    assert parsed["active_tags"] == ["daily", "errands", "music"]
    assert "archived_only" not in parsed["active_tags"]

    html = test_client.get("/").get_data(as_text=True)
    assert 'id="tag-filter-form"' in html
    assert 'id="tag-filter-input"' in html
    assert 'id="btn-tag-filter-submit"' in html
    assert 'id="filtered-agenda-container"' in html
    assert "tagsList.every(filterTag => c.tags.includes(filterTag))" in html
    