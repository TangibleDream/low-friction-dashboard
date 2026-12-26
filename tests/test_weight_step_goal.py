from datetime import datetime
from utils.board_etl import update_step_goal_from_weight


def _today_str():
    now = datetime.now()
    return f"{now.month}/{now.day}"


def test_weight_gain_adds_1000_steps_and_zeno_subtasks(tmp_path):
    task_file = tmp_path / "tasks.txt"
    t = _today_str()
    task_file.write_text(
        f"* {t} Walk 10000 steps #steps\n"
        "  * Walk 5000\n"
        "\n"
        "# Done\n"
        "x * 12/22 Weigh in\n"
        "✓ 195.0\n"
        "x * 12/22 Walk 10000 steps #steps\n"
        f"x * {t} Weigh in\n"
        "✓ 196.2\n"
    )

    result = update_step_goal_from_weight(str(task_file), 196.2)
    assert result is not None
    assert result["new_goal"] == 11000

    content = task_file.read_text()
    assert f"* {t} Walk 11000 steps #steps" in content
    assert "  * Walk 5500" in content
    assert "  * Walk 8250" in content


def test_weight_loss_above_10000_reduces_by_1000(tmp_path):
    task_file = tmp_path / "tasks.txt"
    t = _today_str()
    task_file.write_text(
        f"* {t} Walk 12000 steps #steps\n"
        "\n"
        "# Done\n"
        "x * 12/22 Weigh in\n"
        "✓ 196.0\n"
        "x * 12/22 Walk 12000 steps #steps\n"
        f"x * {t} Weigh in\n"
        "✓ 194.8\n"
    )

    result = update_step_goal_from_weight(str(task_file), 194.8)
    assert result is not None
    assert result["new_goal"] == 11000
    assert f"* {t} Walk 11000 steps #steps" in task_file.read_text()


def test_weight_maintained_at_10000_stays_at_10000(tmp_path):
    task_file = tmp_path / "tasks.txt"
    t = _today_str()
    task_file.write_text(
        f"* {t} Walk 10000 steps #steps\n"
        "\n"
        "# Done\n"
        "x * 12/22 Weigh in\n"
        "✓ 195.0\n"
        "x * 12/22 Walk 10000 steps #steps\n"
        f"x * {t} Weigh in\n"
        "✓ 195.0\n"
    )

    result = update_step_goal_from_weight(str(task_file), 195.0)
    assert result is not None
    assert result["new_goal"] == 10000
    