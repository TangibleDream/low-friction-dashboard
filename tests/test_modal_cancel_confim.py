import pytest
from playwright.sync_api import Page, Route, expect
import web_app

BASE_URL = "http://localhost"


@pytest.fixture
def modal_app(tmp_path, monkeypatch, page: Page):
    file_path = tmp_path / "tasks.txt"
    file_path.write_text("* 12/22 Existing task #focus\n\n# Done\n")
    monkeypatch.setattr(web_app, "TASK_FILE", file_path)
    web_app.app.config["TESTING"] = True
    test_client = web_app.app.test_client()

    def handle_route(route: Route):
        url = route.request.url
        if not url.startswith(BASE_URL):
            route.continue_()
            return
        if url[len(BASE_URL):].startswith("/stream"):
            route.abort()
            return
        resp = test_client.open(
            url[len(BASE_URL):] or "/",
            method=route.request.method,
            headers=dict(route.request.headers),
            data=route.request.post_data_buffer,
        )
        route.fulfill(status=resp.status_code, headers=dict(resp.headers), body=resp.get_data())
    
    page.route("**/*", handle_route)
    yield BASE_URL
    page.unroute("**/*", handle_route)

def test_dirty_add_modal_prompts_before_closing_and_preserves_work(modal_app, page: Page):
    page.goto(modal_app, wait_until="domcontentloaded")
    page.locator('button[data-bs-target="#addTaskModal"]').click()
    modal = page.locator("#addTaskModal")
    expect(modal).to_be_visible()

    desc = page.locator("#task-desc")
    # Wait for shown.bs.modal to finish focusing #task-desc and snapshotting initial values
    expect(desc).to_be_focused()
    desc.fill("Detailed task with lots of notes")

    # 1. Dismiss confirm -> modal stays open, text preserved
    dialogs = []
    def dismiss_once(dialog):
        dialogs.append(dialog.message)
        dialog.dismiss()

    page.once("dialog", dismiss_once)
    page.keyboard.press("Escape")

    assert len(dialogs) == 1
    assert "unsaved" in dialogs[0].lower()
    expect(modal).to_be_visible()
    expect(desc).to_have_value("Detailed task with lots of notes")

    # 2. Accept confirm -> modal closes
    page.once("dialog", lambda d: d.accept())
    page.keyboard.press("Escape")
    expect(modal).to_be_hidden()


def test_clean_add_modal_closes_without_prompt(modal_app, page: Page):
    page.goto(modal_app, wait_until="domcontentloaded")
    page.locator('button[data-bs-target="#addTaskModal"]').click()
    modal = page.locator("#addTaskModal")
    expect(modal).to_be_visible()

    # Wait for shown.bs.modal to move focus into the modal
    expect(page.locator("#task-desc")).to_be_focused()

    dialog_triggered = False
    def on_dialog(dialog):
        nonlocal dialog_triggered
        dialog_triggered = True
        dialog.dismiss()

    page.on("dialog", on_dialog)
    page.keyboard.press("Escape")

    expect(modal).to_be_hidden()
    assert not dialog_triggered
    