import time
import pytest
from pytest_bdd import scenarios, given, when, then, parsers
from playwright.sync_api import Page, Route, expect
import web_app

scenarios("../features/sleep_score_entry.feature")

BASE_URL = "http://localhost"


@pytest.fixture
def live_app(tmp_path, monkeypatch, page: Page):
    file_path = tmp_path / "tasks.txt"
    monkeypatch.setattr(web_app, "TASK_FILE", file_path)
    web_app.app.config["TESTING"] = True
    test_client = web_app.app.test_client()

    def handle_route(route: Route):
        req = route.request
        url = req.url
        if not url.startswith(BASE_URL):
            route.abort()
            return

        path = url[len(BASE_URL):] or "/"
        if path.startswith("/stream"):
            route.abort()
            return

        resp = test_client.open(
            path,
            method=req.method,
            headers=dict(req.headers),
            data=req.post_data_buffer,
        )
        route.fulfill(
            status=resp.status_code,
            headers=dict(resp.headers),
            body=resp.get_data(),
        )

    page.route("**/*", handle_route)
    yield BASE_URL, file_path
    page.unroute("**/*", handle_route)


@given(parsers.parse('the task file contains an active focused task "{task_line}"'))
def seed_task_file(live_app, task_line: str):
    _, task_file = live_app
    task_file.write_text(f"{task_line}\n\n# Done\n")


@when("I load the dashboard page")
def load_dashboard(page: Page, live_app):
    base_url, _ = live_app
    page.goto(base_url, wait_until="domcontentloaded")


@then(parsers.parse('the "{task_title}" task row should display an inline input with placeholder "{placeholder}"'))
def verify_inline_input_placeholder(page: Page, task_title: str, placeholder: str):
    row = page.locator("tr.task-row", has_text=task_title)
    inline_input = row.locator("input.weigh-in-input")
    expect(inline_input).to_be_visible()
    expect(inline_input).to_have_attribute("placeholder", placeholder)


@then(parsers.parse('the "Done" button for "{task_title}" should be disabled'))
def verify_done_disabled(page: Page, task_title: str):
    row = page.locator("tr.task-row", has_text=task_title)
    expect(row.locator("button.btn-complete-task")).to_be_disabled()


@when(parsers.parse('I enter "{value}" into the inline input for "{task_title}"'))
def enter_inline_value(page: Page, value: str, task_title: str):
    row = page.locator("tr.task-row", has_text=task_title)
    row.locator("input.weigh-in-input").fill(value)


@then(parsers.parse('the "Done" button for "{task_title}" should be enabled'))
def verify_done_enabled(page: Page, task_title: str):
    row = page.locator("tr.task-row", has_text=task_title)
    expect(row.locator("button.btn-complete-task")).to_be_enabled()


@when(parsers.parse('I press "Enter" inside the inline input for "{task_title}"'))
def press_enter_inline(page: Page, task_title: str):
    row = page.locator("tr.task-row", has_text=task_title)
    row.locator("input.weigh-in-input").press("Enter")


@then(parsers.parse('the task file "# Done" section should contain "{parent_title}" with subtask "{subtask_val}"'))
def verify_done_section_entry(live_app, parent_title: str, subtask_val: str):
    _, task_file = live_app
    for _ in range(20):
        content = task_file.read_text()
        if "# Done" in content:
            done_section = content.split("# Done", 1)[1]
            if parent_title in done_section and subtask_val in done_section:
                return
        time.sleep(0.05)

    done_section = task_file.read_text().split("# Done", 1)[-1]
    assert parent_title in done_section
    assert subtask_val in done_section


@when("I open the add task modal")
def open_add_modal(page: Page):
    page.locator('button[data-bs-target="#addTaskModal"]').click()
    expect(page.locator("#addTaskModal")).to_be_visible()


@when(parsers.parse('I type "{text}" into the task description field'))
def type_task_description(page: Page, text: str):
    page.locator("#task-desc").fill(text)


@then(parsers.parse('the subtask input placeholder in the add task modal should be "{expected_placeholder}"'))
def verify_modal_subtask_placeholder(page: Page, expected_placeholder: str):
    subtask_input = page.locator("#subtasks-container .subtask-input").first
    expect(subtask_input).to_have_attribute("placeholder", expected_placeholder)

@given(parsers.parse('the task file contains an active task "{task_line}"'))
def seed_unfocused_task_file(live_app, task_line: str):
    _, task_file = live_app
    task_file.write_text(f"{task_line}\n\n# Done\n")


@then(parsers.parse('the inline input for "{task_title}" should be hidden'))
def verify_inline_input_hidden(page: Page, task_title: str):
    row = page.locator(".task-row", has_text=task_title)
    expect(row.locator("input.weigh-in-input")).to_be_hidden()


@when(parsers.parse('I select the "{task_title}" task row'))
def select_task_row(page: Page, task_title: str):
    row = page.locator(".task-row", has_text=task_title)
    row.click()