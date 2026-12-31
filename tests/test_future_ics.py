import pytest
from conftest import fmt_date
from datetime import datetime, timedelta

def test_export_ics_timed_future_task(client):
    test_client, _ = client
    raw = "! 1/27/27 14:30-15:15 Dentist Appointment @health #priority"
    resp = test_client.get("/export_ics", query_string={"raw": raw})

    assert resp.status_code == 200
    assert "text/calendar" in resp.content_type
    assert 'attachment; filename="dentist_appointment.ics"' in resp.headers.get("Content-Disposition", "")

    body = resp.get_data(as_text=True)
    assert "BEGIN:VCALENDAR" in body
    assert "BEGIN:VEVENT" in body
    assert "SUMMARY:Dentist Appointment" in body
    assert "DTSTART:20270127T143000" in body
    assert "DTEND:20270127T151500" in body
    assert "END:VEVENT" in body
    assert "END:VCALENDAR" in body


def test_export_ics_all_day_future_task(client):
    test_client, _ = client
    raw = "* 12/31/26 Year-End Review #planning"
    resp = test_client.get("/export_ics", query_string={"raw": raw})

    assert resp.status_code == 200
    body = resp.get_data(as_text=True)
    assert "SUMMARY:Year-End Review" in body
    assert "DTSTART;VALUE=DATE:20261231" in body
    assert "DTEND;VALUE=DATE:20270101" in body


def test_export_ics_missing_raw_returns_400(client):
    test_client, _ = client
    resp = test_client.get("/export_ics")
    assert resp.status_code == 400


def test_future_task_renders_ics_button(client):
    test_client, test_file = client
    test_file.write_text(f"* {fmt_date(datetime.now() + timedelta(days=5))} Year-End Review #planning\n\n# Done\n")

    resp = test_client.get("/")
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    assert "btn-export-ics" in html
    assert "/export_ics?raw=" in html
