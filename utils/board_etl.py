import calendar
from datetime import datetime, timedelta
import html
import json
from pathlib import Path
import re
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.columns import Columns

console = Console()

def complete_task(file_path: str, raw_line: str, preserve_subtasks: bool = True, extra_subtask: str = None) -> None:
    path = Path(file_path)
    motive_lines = []
    material_lines = []
    if not path.exists():
        return
    lines = path.read_text().splitlines()
    new_lines = []
    completed_block = []
    removing = False

    now = datetime.now()
    today_str = f"{now.month}/{now.day}"

    target_clean = html.unescape(raw_line).strip()

    # Determine recurrence target date
    next_dt = None

    # 1. Check #not-<weekday>
    not_wday_match = re.search(
        r'#not-(Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday)\b', 
        target_clean, 
        re.IGNORECASE
    )

    if not_wday_match:
        wday_map = {
            "monday": 0, "tuesday": 1, "wednesday": 2, "thursday": 3,
            "friday": 4, "saturday": 5, "sunday": 6
        }
        excluded_wday = wday_map[not_wday_match.group(1).lower()]
        candidate_dt = now + timedelta(days=1)
        if candidate_dt.weekday() == excluded_wday:
            candidate_dt += timedelta(days=1)
        next_dt = candidate_dt

    # 2. Check #nth-weekday pattern
    elif re.search(
        r'#(1st|2nd|3rd|4th|5th)-(Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday)\b', 
        target_clean, 
        re.IGNORECASE
    ):
        nth_match = re.search(
            r'#(1st|2nd|3rd|4th|5th)-(Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday)\b', 
            target_clean, 
            re.IGNORECASE
        )
        ord_map = {"1st": 1, "2nd": 2, "3rd": 3, "4th": 4, "5th": 5}
        wday_map = {
            "monday": 0, "tuesday": 1, "wednesday": 2, "thursday": 3,
            "friday": 4, "saturday": 5, "sunday": 6
        }
        ordinal = ord_map[nth_match.group(1).lower()]
        target_wday = wday_map[nth_match.group(2).lower()]
        next_dt = get_nth_weekday_of_next_month(now, ordinal, target_wday)

    # 3. Check #monthly
    elif re.search(r'#monthly\b', target_clean, re.IGNORECASE):
        next_dt = get_next_month_date(now)

    # 4. Check #weekdays
    elif re.search(r'#weekdays\b', target_clean, re.IGNORECASE):
        current_wday = now.weekday()
        days_offset = 3 if current_wday == 4 else (2 if current_wday == 5 else 1)
        next_dt = now + timedelta(days=days_offset)

    # 5. Check #daily
    elif re.search(r'#daily\b', target_clean, re.IGNORECASE):
        next_dt = now + timedelta(days=1)

    # 6. Check #X-days
    else:
        x_days_match = re.search(r'#(\d+)-days?\b', target_clean, re.IGNORECASE)
        if x_days_match:
            next_dt = now + timedelta(days=int(x_days_match.group(1)))

    # Strip #focus case-insensitively
    clean_target = re.sub(r'\s*#focus\b', '', target_clean, flags=re.IGNORECASE)

    for line in lines:
        if line.strip().lower() == target_clean.lower():
            removing = True

            date_match = re.search(r'(?<!\d:)\b(\d{1,2}/\d{1,2})\b(?!\:\d{2})', clean_target)
            if not date_match:
                completed_block.append(insert_date_at_front(clean_target, today_str))
            else:
                completed_block.append(clean_target)

            if extra_subtask:
                completed_block.append(f"* {extra_subtask.lstrip('* ').strip()}")
            continue
        
        if removing and (line.startswith(" ") or line.startswith("\t")):
            if line.strip().startswith(">"):
                motive_lines.append(line)
            elif line.strip().startswith("+"):
                material_lines.append(line)
            elif preserve_subtasks:
                completed_block.append(line.strip())
            continue
        else:
            removing = False

        new_lines.append(line)

    recurring_block = []
    if next_dt is not None and completed_block:
        if next_dt.year != now.year:
            next_date_str = f"{next_dt.month}/{next_dt.day}/{str(next_dt.year)[-2:]}"
        else:
            next_date_str = f"{next_dt.month}/{next_dt.day}"

        recurring_line = clean_target
        if re.search(r'(?<!\d:)\b(\d{1,2}/\d{1,2}(?:/\d{2,4})?)\b(?!\:\d{2})', recurring_line):
            recurring_line = re.sub(
                r'(?<!\d:)\b\d{1,2}/\d{1,2}(?:/\d{2,4})?\b(?!\:\d{2})', 
                next_date_str, 
                recurring_line, 
                count=1
            )
        else:
            recurring_line = insert_date_at_front(recurring_line, next_date_str)

        if recurring_block:
            active_upper = [
                l.strip().lower() for l in new_lines
                if not l.strip().startswith("# Done")
            ]
            recurring_block = [
                r for r in recurring_block
                if r.strip().lower() not in active_upper
            ]
        recurring_block.append(recurring_line)
        recurring_block.extend(motive_lines)
        recurring_block.extend(material_lines)

    if completed_block:
        done_idx = None
        for idx, line in enumerate(new_lines):
            if line.strip() == "# Done":
                done_idx = idx
                break

        if done_idx is not None:
            final_lines = new_lines[:done_idx] + recurring_block + new_lines[done_idx:]
        else:
            final_lines = new_lines + recurring_block

        if "# Done" not in final_lines:
            final_lines.append("\n# Done")

        for item in completed_block:
            clean_item = re.sub(r'^(?:x\s*)+', '', item)
            final_lines.append(f"x {clean_item}")
        final_lines = normalize_task_lines(final_lines)
        path.write_text("\n".join(final_lines) + "\n")

def delete_line(file_path: str, raw_line: str) -> None:
    path = Path(file_path)
    if not path.exists():
        return

    lines = path.read_text().splitlines()
    new_lines = []
    deleting = False
    target_clean = raw_line.strip()

    matched = False
    for line in lines:
        if not matched and line.strip() == target_clean:
            deleting = True
            matched = True
            continue

        if deleting:
            if line.startswith(" ") or line.startswith("\t"):
                continue
            else:
                deleting = False

        new_lines.append(line)
    new_lines = normalize_task_lines(new_lines)
    path.write_text("\n".join(new_lines) + "\n")

def get_next_month_date(base_date: datetime) -> datetime:
    """Calculates the same calendar day in the following month (handling month-end overflows)."""
    month = base_date.month % 12 + 1
    year = base_date.year + (base_date.month // 12)
    max_days = calendar.monthrange(year, month)[1]
    day = min(base_date.day, max_days)
    return datetime(year, month, day)

def get_nth_weekday_of_next_month(base_date: datetime, ordinal: int, target_weekday: int) -> datetime:
    """
    Finds the Nth occurrence (1-5) of target_weekday (0=Monday..6=Sunday) in the next month.
    If the 5th occurrence doesn't exist, falls back to the final matching weekday of that month.
    """
    next_m = base_date.month % 12 + 1
    year = base_date.year + (base_date.month // 12)
    
    # Collect all matching weekdays in the target month
    cal = calendar.Calendar(firstweekday=0)
    matching_days = [
        day for day, wday in cal.itermonthdays2(year, next_m)
        if day != 0 and wday == target_weekday
    ]
    
    target_day = matching_days[ordinal - 1] if len(matching_days) >= ordinal else matching_days[-1]
    return datetime(year, next_m, target_day)

def insert_date_at_front(raw_line: str, date_str: str) -> str:
    """
    Inserts date_str right after the task symbol (!, *, ?), or at the beginning 
    if no symbol is present.
    Example: "* Dry Whites" -> "* 10/17 Dry Whites"
    """
    stripped = raw_line.strip()
    if stripped and stripped[0] in "!*?":
        symbol = stripped[0]
        content = stripped[1:].strip()
        return f"{symbol} {date_str} {content}"
    return f"{date_str} {stripped}"# utils/board_etl.py

def load_social_contacts(config_path: str = "social_contacts.json") -> list[str]:
    """Load personal social contact names from a gitignored JSON file."""
    path = Path(config_path)
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text())
        if isinstance(data, list):
            return [str(name).strip() for name in data if str(name).strip()]
    except (json.JSONDecodeError, OSError):
        pass
    return []

def get_monthly_social_stats(
    file_path: str,
    contacts: list[str] | None = None,
    reference_dt: datetime | None = None,
) -> dict:
    """
    Calculate monthly social interaction percentages from # Done.
    A day counts as social if any entry on that date contains a whole-word
    (case-insensitive) match for any name in contacts.
    """
    if contacts is None:
        contacts = load_social_contacts()

    now = reference_dt or datetime.now()
    today = now.date()
    current_ym = (today.year, today.month)

    path = Path(file_path)
    if not path.exists() or not contacts:
        return {
            "current_month_key": f"{today.year}-{today.month:02d}",
            "current_label": today.strftime("%B %Y"),
            "current_social_days": 0,
            "current_total_days": today.day,
            "current_percentage": 0.0,
            "months": [],
        }

    pattern = re.compile(
        r"\b(?:" + "|".join(re.escape(name) for name in contacts) + r")\b",
        re.IGNORECASE,
    )

    in_done_section = False
    last_seen_done_date = None
    social_days_by_month: dict[tuple[int, int], set] = {}

    for line in path.read_text().splitlines():
        stripped = line.strip()
        if not stripped:
            continue

        if stripped.startswith("# Done"):
            in_done_section = True
            continue
        elif stripped.startswith("#") and in_done_section:
            in_done_section = False
            continue

        if not (in_done_section or stripped.startswith("x ") or stripped.startswith("✓ ")):
            continue

        clean_done = re.sub(r"^(?:x\s*|✓\s*|\*\s*)+", "", stripped).strip()
        leading_date_match = re.match(
            r"^(?:[!*?]\s*)?(\d{1,2}/\d{1,2}(?:/\d{2,4})?)(?=$|\s)",
            clean_done,
        )
        done_dt = parse_date(leading_date_match.group(1)) if leading_date_match else None
        if done_dt:
            done_date = done_dt.date()
            if (
                not re.search(r"\b\d{1,2}/\d{1,2}/\d{2,4}\b", leading_date_match.group(1))
                and done_date > today
            ):
                try:
                    done_date = done_date.replace(year=done_date.year - 1)
                except ValueError:
                    done_date = today
            last_seen_done_date = done_date
        else:
            done_date = last_seen_done_date if last_seen_done_date is not None else today

        if pattern.search(clean_done):
            ym = (done_date.year, done_date.month)
            social_days_by_month.setdefault(ym, set()).add(done_date)

    months = []
    for ym in sorted(social_days_by_month.keys(), reverse=True):
        year, month = ym
        social_days = len(social_days_by_month[ym])
        total_days = today.day if ym == current_ym else calendar.monthrange(year, month)[1]
        pct = round((social_days / total_days) * 100, 1) if total_days > 0 else 0.0
        dt_label = datetime(year, month, 1).strftime("%B %Y")
        months.append(
            {
                "month_key": f"{year}-{month:02d}",
                "label": dt_label,
                "social_days": social_days,
                "total_days": total_days,
                "percentage": pct,
                "dates": sorted(d.isoformat() for d in social_days_by_month[ym]),
            }
        )

    current_entry = next(
        (m for m in months if m["month_key"] == f"{today.year}-{today.month:02d}"),
        None,
    )
    return {
        "current_month_key": f"{today.year}-{today.month:02d}",
        "current_label": today.strftime("%B %Y"),
        "current_social_days": current_entry["social_days"] if current_entry else 0,
        "current_total_days": today.day,
        "current_percentage": current_entry["percentage"] if current_entry else 0.0,
        "months": months,
    }

def make_line_today(line: str) -> str:
    today = datetime.now()
    today_str = f"{today.month}/{today.day}"
    date_pattern = r'\b\d{1,2}/\d{1,2}(?:/\d{2,4})?\b'
    if re.search(date_pattern, line):
        return re.sub(date_pattern, today_str, line, count=1)
    return f"{line.rstrip()} {today_str}"

def move_line_to_bottom(file_path: str, raw_line: str) -> None:
    path = Path(file_path)
    if not path.exists():
        return

    lines = path.read_text().splitlines()
    new_lines = []
    task_block = []
    collecting = False

    target_clean = raw_line.strip()

    for line in lines:
        if line.strip() == target_clean:
            collecting = True
            clean_line = re.sub(r'\s*#focus\b', '', line)
            task_block.append(clean_line)
            continue

        if collecting:
            if line.startswith(" ") or line.startswith("\t"):
                task_block.append(line)
                continue
            else:
                collecting = False

        new_lines.append(line)

    if task_block:
        done_idx = None
        for idx, line in enumerate(new_lines):
            if line.strip() == "# Done":
                done_idx = idx
                break

        if done_idx is not None:
            final_lines = new_lines[:done_idx] + task_block + [""] + new_lines[done_idx:]
        else:
            final_lines = new_lines + [""] + task_block

        final_lines = normalize_task_lines(final_lines)
        path.write_text("\n".join(final_lines) + "\n")

def normalize_task_lines(lines):
    """Remove blank lines and deduplicate identical active task blocks above # Done."""
    cleaned = []
    seen_active = set()
    in_done = False
    skip_subtasks = False

    for line in lines:
        stripped = line.strip()
        if not stripped:
            continue

        if stripped.startswith("# Done"):
            in_done = True
            skip_subtasks = False
            cleaned.append(line.rstrip())
            continue

        if in_done:
            cleaned.append(line.rstrip())
            continue

        # Active section: top-level task line
        if not (line.startswith(" ") or line.startswith("\t")):
            skip_subtasks = False
            key = re.sub(r'\s*#focus\b', '', stripped, flags=re.IGNORECASE).lower()
            if key in seen_active:
                skip_subtasks = True
                continue
            seen_active.add(key)
            cleaned.append(line.rstrip())
        else:
            # Indented subtask line
            if not skip_subtasks:
                cleaned.append(line.rstrip())

    return cleaned

def parse_date(content_str):
    if not content_str:
        return None
    
    date_match = re.search(r'(?<!\d:)\b(\d{1,2})/(\d{1,2})(?:/(\d{2,4}))?\b(?!\:\d{2})', content_str)
    if date_match:
        month, day = int(date_match.group(1)), int(date_match.group(2))
        year_part = date_match.group(3)
        if year_part:
            year = int(year_part)
            if year < 100:
                year += 2000
        else:
            year = datetime.now().year
        return datetime(year, month, day)
    return None

def parse_line_ord(raw_line: str) -> float:
    """Extracts numeric value from #ord:N tag. Returns float('inf') if missing or 0."""
    match = re.search(r'#ord:(\d+(?:\.\d+)?)', raw_line, re.IGNORECASE)
    if match:
        val = float(match.group(1))
        return val if val > 0 else float('inf')
    return float('inf')

def sort_task_list(tasks: list) -> list:
    """
    Sorts tasks by tier hierarchy:
    1. Priority status (! symbol or #priority tag)
    2. Focus status (#focus tag)
    3. Ascending ord_score (#ord:10 < #ord:20 < float('inf'))
    4. Preserves original file sequence
    """
    return sorted(
        tasks,
        key=lambda t: (
            not (t.get("symbol") == "!" or "priority" in t.get("tags", [])),  # Tier 0: Priority first
            not ("focus" in t.get("tags", [])),                              # Tier 1: Focus second
            t.get("ord_score", float("inf"))                                 # Tier 2: Ascending #ord value
        )
    )

def parse_tasks(file_path: str):
    today_tasks = []
    future_tasks = []
    completed_tasks = []
    completed_by_date = {}
    last_seen_done_date = None
    today_fib_completed = 0.0
    today_fib_remaining = 0.0
    today_date = datetime.now().date()
    today_str_slash = f"{today_date.month}/{today_date.day}"
    internal_tags = {"focus", "preserve_subtasks", "keep_subtasks"}
    active_tags_set = set()
    for t in today_tasks + future_tasks:
        for tag in t.get("tags", []):
            low = tag.lower()
            if low not in internal_tags and not low.startswith("fib:"):
                active_tags_set.add(tag)

    active_tags = sorted(active_tags_set, key=lambda s: s.lower())

    if not Path(file_path).exists():
        return {
            "today": today_tasks, 
            "future": future_tasks, 
            "completed": completed_tasks, 
            "all_tags": [],
            "today_fib_completed": 0,
            "today_fib_remaining": 0
        }

    current_task = None
    in_done_section = False

    with open(file_path, "r") as f:
        for line in f:
            raw_line = line.rstrip()
            stripped = raw_line.strip()

            if not stripped:
                continue

            if stripped.startswith("# Done"):
                in_done_section = True
                continue

            # Process completed tasks section
            if stripped.startswith("x ") or (in_done_section and not (stripped and stripped[0] in "!*?-0123456789")):
                clean_done = re.sub(r'^(?:x\s*)+', '', stripped)
                clean_done = re.sub(r'^\*\s*', '', clean_done)
                if clean_done:
                    # Strip leading checkmark if preserved subtask was saved with ✓
                    clean_done = re.sub(r'^✓\s*', '', clean_done)
                    completed_tasks.append(clean_done)

                    # Only extract a completion date if it appears at the start of the entry
                    leading_date_match = re.match(r'^(?:[!*?]\s*)?(\d{1,2}/\d{1,2}(?:/\d{2,4})?)(?=$|\s)', clean_done)
                    done_dt = parse_date(leading_date_match.group(1)) if leading_date_match else None
                    if done_dt:
                        done_date = done_dt.date()
                        if not re.search(r'\b\d{1,2}/\d{1,2}/\d{2,4}\b', leading_date_match.group(1)) and done_date > today_date:
                            try:
                                done_date = done_date.replace(year=done_date.year - 1)
                            except ValueError:
                                done_date = today_date
                        last_seen_done_date = done_date
                    else:
                        done_date = last_seen_done_date if last_seen_done_date is not None else today_date

                    completed_by_date.setdefault(done_date, []).append(clean_done)
                    
                    # Track completed fibonacci points for today
                    done_fib_match = re.search(r'#fib:(\d+(?:\.\d+)?)', clean_done, re.IGNORECASE)
                    if done_fib_match:
                        date_match = re.search(r'(?<!\d:)\b(\d{1,2}/\d{1,2})\b(?!\:\d{2})', clean_done)
                        if date_match:
                            if date_match.group(1) == today_str_slash:
                                today_fib_completed += float(done_fib_match.group(1))
                        else:
                            today_fib_completed += float(done_fib_match.group(1))
                continue

            if stripped.startswith("# "):
                continue

            if raw_line.startswith(" ") or raw_line.startswith("\t"):
                if current_task is not None and not in_done_section:
                    if stripped.startswith(">"):
                        motive_line = stripped[1:].strip()
                        current_task['motive'] = (
                            f"{current_task['motive']}\n{motive_line}"
                            if current_task['motive']
                            else motive_line
                        )
                    elif stripped.startswith("+"):
                        mat_line = stripped[1:].strip()
                        current_task['materials'] = (
                            f"{current_task['materials']}\n{mat_line}"
                            if current_task['materials']
                            else mat_line
                        )
                    else:
                        sub_title = re.sub(r'^\*\s*', '', stripped)
                        current_task['subtasks'].append(sub_title)
                continue

            first_char = stripped[0]
            if first_char in "!*?":
                symbol = first_char
                content = stripped[1:].strip()
            elif first_char in "-0123456789":
                symbol = "*"
                content = stripped.lstrip("- ").strip()
            else:
                continue

            in_done_section = False

            parsed_dt = parse_date(content)

            time_match = re.search(
                r'\b((?:\d{1,2}/\d{1,2}(?:/\d{2,4})?\s+)?\d{1,2}:\d{2}(?:\s*-\s*\d{1,2}:\d{2})?)\b', 
                content
            )
            time_str = time_match.group(1) if time_match else None
            
            date_match = re.search(r'\b(\d{1,2}/\d{1,2}(?:/\d{2,4})?)\b', content)
            date_str = date_match.group(1) if date_match else None

            contexts = re.findall(r'@([\w-]+)', content)
            raw_tags = re.findall(r'#([\w-]+(?::[\w-]+)?)', content)
            tags = [t.lower() for t in raw_tags]

            preserve_subtasks = ("preserve_subtasks" in tags) or ("keep_subtasks" in tags)

            fib_score = None
            for tag in tags:
                if tag.startswith("fib:"):
                    fib_score = tag.split(":", 1)[1]
                    break

            clean_title = content
            if time_str:
                clean_title = clean_title.replace(time_str, '')
            elif date_str:
                clean_title = clean_title.replace(date_str, '')

            for c in contexts:
                clean_title = re.sub(rf'@{re.escape(c)}\b', '', clean_title, flags=re.IGNORECASE)
            for t in raw_tags:
                clean_title = re.sub(rf'#{re.escape(t)}\b', '', clean_title, flags=re.IGNORECASE)

            clean_title = re.sub(r'\s+', ' ', clean_title).strip()

            base_time = time_str or date_str
            display_time = base_time
            if parsed_dt and base_time:
                day_prefix = parsed_dt.strftime("%a")
                if re.match(r'^\d{1,2}/\d{1,2}', base_time):
                    display_time = f"{day_prefix} {base_time}"
                else:
                    display_time = f"{day_prefix} {parsed_dt.month}/{parsed_dt.day} {base_time}"
            elif parsed_dt:
                display_time = f"{parsed_dt.strftime('%a')} {parsed_dt.month}/{parsed_dt.day}"

            current_task = {
                'symbol': symbol,
                'title': clean_title,
                'time': base_time,
                'display_time': display_time,
                'parsed_date': parsed_dt,
                'contexts': contexts,
                'tags': tags,
                'fib_score': fib_score,
                'preserve_subtasks': preserve_subtasks,
                'motive': '',
                'materials': '',
                'subtasks': [],
                'ord_score': parse_line_ord(line),
                'raw': stripped
            }
            
            if parsed_dt and parsed_dt.date() > today_date:
                future_tasks.append(current_task)
            else:
                today_tasks.append(current_task)
                if fib_score:
                    try:
                        today_fib_remaining += float(fib_score)
                    except ValueError:
                        pass

    # Sort tasks according to priority -> focus -> #ord hierarchy
    today_tasks = sort_task_list(today_tasks)
    future_tasks = sort_future_tasks(future_tasks)
    # Calculate total scheduled Fibonacci per future date and mark the first task of each day
    future_fib_by_date = {}
    for task in future_tasks:
        p_dt = task.get("parsed_date")
        if not p_dt:
            continue
        day_key = p_dt.date()
        fib_val = float(task["fib_score"]) if task.get("fib_score") is not None else 0.0
        future_fib_by_date[day_key] = future_fib_by_date.get(day_key, 0.0) + fib_val

    seen_future_days = set()
    for task in future_tasks:
        p_dt = task.get("parsed_date")
        if not p_dt:
            task["is_first_of_day"] = False
            task["day_total_fib"] = 0
            continue

        day_key = p_dt.date()
        if day_key not in seen_future_days:
            seen_future_days.add(day_key)
            task["is_first_of_day"] = True
            total_val = future_fib_by_date.get(day_key, 0.0)
            task["day_total_fib"] = int(total_val) if total_val.is_integer() else round(total_val, 1)
        else:
            task["is_first_of_day"] = False
            task["day_total_fib"] = 0

    # Inside parse_tasks() in utils/board_etl.py:

    all_tags = set()
    obsidian_link_history = set()
    obsidian_pattern = re.compile(r'\[([^\]]+)\]\((obsidian://[^\s)]+)\)')

    path = Path(file_path)
    if path.exists():
        content_text = path.read_text()

        # Extract Obsidian links
        for match in obsidian_pattern.finditer(content_text):
            title, url = match.groups()
            obsidian_link_history.add(f"[{title}]({url})")

        # Extract all tags (supporting hyphens, underscores, and colons)
        found_tags = re.findall(r'(?<!\S)#([a-zA-Z0-9_\-]+(?::[a-zA-Z0-9_\-]+)?)', content_text)
        for t in found_tags:
            t_lower = t.lower()
            if t_lower not in ('focus', 'priority', 'preserve_subtasks', 'keep_subtasks') and not t_lower.startswith(('fib:', 'ord:')):
                all_tags.add(t)
    months_map = {}
    for d in sorted(completed_by_date.keys(), reverse=True):
        ym_key = (d.year, d.month)
        if ym_key not in months_map:
            months_map[ym_key] = {
                "month_key": f"{d.year}-{d.month:02d}",
                "label": d.strftime("%B %Y"),
                "short_label": d.strftime("%B"),
                "count": 0,
                "days": []
            }
        items = list(reversed(completed_by_date[d]))  # Most recently completed on that day first
        months_map[ym_key]["count"] += len(items)
        months_map[ym_key]["days"].append({
            "date_iso": d.strftime("%Y-%m-%d"),
            "label": "Today" if d == today_date else ("Yesterday" if d == today_date - timedelta(days=1) else d.strftime("%a, %b %d")),
            "tasks": items
        })

    completed_calendar = [months_map[k] for k in sorted(months_map.keys(), reverse=True)]
    internal_tags = {"focus", "preserve_subtasks", "keep_subtasks"}
    active_tags_set = set()
    for t in today_tasks + future_tasks:
        for tag in t.get("tags", []):
            low = tag.lower()
            if low not in internal_tags and not low.startswith("fib:"):
                active_tags_set.add(tag)

    active_tags = sorted(active_tags_set, key=lambda s: s.lower())

    return {
        "active_tags": active_tags,
        "today": today_tasks,
        "future": future_tasks,
        "completed": completed_tasks,
        "completed_calendar": completed_calendar,
        "all_tags": sorted(list(all_tags)),
        "obsidian_links": sorted(list(obsidian_link_history)),
        "today_fib_completed": int(today_fib_completed) if today_fib_completed.is_integer() else today_fib_completed,
        "today_fib_remaining": int(today_fib_remaining) if today_fib_remaining.is_integer() else today_fib_remaining
    }

def parse_time_minutes(time_str: str) -> int:
    """
    Extracts start time in minutes from midnight (e.g., '11/12 16:00' -> 960).
    Returns 24 * 60 (1440) for date-only tasks so timed tasks sort first on that date.
    """
    if not time_str:
        return 24 * 60
    match = re.search(r'(?:^|\s)(\d{1,2}):(\d{2})', time_str)
    if match:
        hours, minutes = int(match.group(1)), int(match.group(2))
        return hours * 60 + minutes
    return 24 * 60

def sort_future_tasks(tasks: list) -> list:
    """
    Sorts future tasks chronologically:
    1. Calendar date ascending (parsed_date)
    2. Start time ascending (timed tasks before untimed tasks on the same date)
    3. Priority status (! or #priority)
    4. Ascending #ord score
    """
    return sorted(
        tasks,
        key=lambda t: (
            t.get("parsed_date") or datetime.max,
            parse_time_minutes(t.get("time")),
            not (t.get("symbol") == "!" or "priority" in t.get("tags", [])),
            t.get("ord_score", float("inf"))
        )
    )

def render_dashboard(data):
    """Renders a Rich terminal view of today's schedule structure and task panels."""
    if isinstance(data, dict):
        tasks = data.get("today", [])
        future = data.get("future", [])
    else:
        tasks = data
        future = []

    console.clear()
    console.print(Panel("[bold cyan]ADHD Executive Focus Engine[/bold cyan]", expand=False))

    timeline_table = Table(title="[bold]Today's Schedule Structure[/bold]", show_header=True, header_style="bold magenta")
    timeline_table.add_column("Type", style="dim", width=12)
    timeline_table.add_column("Time / Date", width=18)
    timeline_table.add_column("Context", width=12)
    timeline_table.add_column("Task")

    for t in tasks:
        ctx_str = f"@{t['contexts'][0]}" if t['contexts'] else ""
        task_display = f"[bold]{t['title']}[/bold]" if t['symbol'] == '!' else t['title']
        if t['subtasks']:
            for sub in t['subtasks']:
                task_display += f"\n  [dim]↳ {sub}[/dim]"

        if t['symbol'] == '!':
            timeline_table.add_row("[bold red]STRONG[/bold red]", t['time'] or "Today", ctx_str, task_display)
        elif t['symbol'] == '?':
            timeline_table.add_row("[dim yellow]ARBITRARY[/dim yellow]", t['time'] or "Flexible", ctx_str, f"[italic dim]{task_display}[/italic dim]")
        elif t['symbol'] == '*':
            timeline_table.add_row("[cyan]FLUID[/cyan]", t['time'] or "Flexible", ctx_str, task_display)

    quick_tasks = [
        f"• {t['title']}" for t in tasks
        if 'quick' in t['tags'] or 'low_energy' in t['tags'] or t.get('fib_score') == '0'
    ]
    waiting_tasks = [
        f"• {t['title']} [dim]({' '.join(f'#{tag}' for tag in t['tags'])})[/dim]"
        for t in tasks if any(tag == 'wait' or tag.startswith('wait:') for tag in t['tags'])
    ]

    quick_panel = Panel(
        "\n".join(quick_tasks) if quick_tasks else "[dim]None logged[/dim]",
        title="⚡ Low-Hanging Fruit (<15m / Low Energy)",
        border_style="green"
    )
    
    waiting_panel = Panel(
        "\n".join(waiting_tasks) if waiting_tasks else "[dim]None logged[/dim]",
        title="⏳ Gap Fillers (While Waiting on Main Task)",
        border_style="yellow"
    )

    console.print(timeline_table)
    if future:
        future_text = "\n".join(f"• [{t['time'] or 'Future'}] {t['title']}" for t in future[:3])
        if len(future) > 3:
            future_text += f"\n[dim]...and {len(future) - 3} more[/dim]"
        console.print(Panel(future_text, title=f"📅 Future Tasks ({len(future)} Scheduled)", border_style="cyan"))

    console.print(Columns([quick_panel, waiting_panel]))

def shift_line_to_tomorrow(raw_line: str) -> str:
    now = datetime.now()
    today_date = now.date()
    tomorrow_date = today_date + timedelta(days=1)

    date_match = re.search(r'(?<!\d:)\b(\d{1,2}/\d{1,2}(?:/\d{2,4})?)\b(?!\:\d{2})', raw_line)

    if date_match:
        parts = list(map(int, date_match.group(1).split('/')))
        month, day = parts[0], parts[1]
        year = (2000 + parts[2] if parts[2] < 100 else parts[2]) if len(parts) == 3 else now.year
        try:
            current_dt = datetime(year, month, day).date()
            next_dt = current_dt + timedelta(days=1)
            new_date_str = f"{next_dt.month}/{next_dt.day}/{next_dt.strftime('%y')}" if next_dt.year != now.year else f"{next_dt.month}/{next_dt.day}"
            return raw_line[:date_match.start(1)] + new_date_str + raw_line[date_match.end(1):]
        except ValueError:
            pass

    tomorrow_str = f"{tomorrow_date.month}/{tomorrow_date.day}/{tomorrow_date.strftime('%y')}" if tomorrow_date.year != now.year else f"{tomorrow_date.month}/{tomorrow_date.day}"
    return f"{raw_line.strip()} {tomorrow_str}"

def get_last_week_daily_fib_avg(file_path: str, reference_dt: datetime = None) -> float:
    """
    Calculates last closed week's (Mon-Sun) average daily completed Fibonacci points.
    """
    path = Path(file_path)
    if not path.exists():
        return 0.0

    now = reference_dt or datetime.now()
    today = now.date()
    days_since_sunday = (today.weekday() + 1) % 7
    last_closed_sunday = today - timedelta(days=days_since_sunday)
    last_week_monday = last_closed_sunday - timedelta(days=6)

    in_done_section = False
    last_seen_done_date = None
    weekly_total = 0.0

    for line in path.read_text().splitlines():
        stripped = line.strip()
        if stripped.startswith("# Done"):
            in_done_section = True
            continue
        elif stripped.startswith("#") and in_done_section:
            in_done_section = False

        if in_done_section or stripped.startswith("x ") or stripped.startswith("✓ "):
            clean_done = re.sub(r'^(?:x\s*|✓\s*|\*\s*)+', '', stripped).strip()
            leading_date_match = re.match(
                r'^(?:[!*?]\s*)?(\d{1,2}/\d{1,2}(?:/\d{2,4})?)(?=$|\s)',
                clean_done
            )
            done_dt = parse_date(leading_date_match.group(1)) if leading_date_match else None
            if done_dt:
                done_date = done_dt.date()
                if not re.search(r'\b\d{1,2}/\d{1,2}/\d{2,4}\b', leading_date_match.group(1)) and done_date > today:
                    try:
                        done_date = done_date.replace(year=done_date.year - 1)
                    except ValueError:
                        done_date = today
                last_seen_done_date = done_date
            else:
                done_date = last_seen_done_date if last_seen_done_date is not None else today

            fib_match = re.search(r'#fib:(\d+(?:\.\d+)?)', clean_done, re.IGNORECASE)
            if fib_match and last_week_monday <= done_date <= last_closed_sunday:
                weekly_total += float(fib_match.group(1))

    return weekly_total / 7.0

def shift_task_with_fib_capacity(file_path: str, raw_line: str, reference_dt: datetime = None) -> dict:
    """
    Shifts a task forward starting at tomorrow. If adding the task's #fib score
    pushes a day's total above (last_week_daily_avg * 1.1), advances to the next
    day until a day with enough capacity is found.
    """
    path = Path(file_path)
    now = reference_dt or datetime.now()
    today = now.date()
    tomorrow = today + timedelta(days=1)

    target_clean = html.unescape(raw_line).strip()
    fib_match = re.search(r'#fib:(\d+(?:\.\d+)?)', target_clean, re.IGNORECASE)
    task_fib = float(fib_match.group(1)) if fib_match else 0.0

    daily_avg = get_last_week_daily_fib_avg(file_path, reference_dt=now)
    daily_cap = daily_avg * 1.1

    fib_by_date = {}
    if path.exists():
        for line in path.read_text().splitlines():
            stripped = line.strip()
            if not stripped:
                continue
            if stripped.startswith("# Done"):
                break
            if line.startswith(" ") or line.startswith("\t") or stripped.startswith("#"):
                continue
            if stripped == target_clean:
                continue

            dt = parse_date(stripped)
            if dt and dt.date() >= tomorrow:
                line_fib_match = re.search(r'#fib:(\d+(?:\.\d+)?)', stripped, re.IGNORECASE)
                if line_fib_match:
                    d = dt.date()
                    fib_by_date[d] = fib_by_date.get(d, 0.0) + float(line_fib_match.group(1))

    candidate_date = tomorrow
    if task_fib > 0 and daily_cap > 0:
        for _ in range(365):
            existing_fib = fib_by_date.get(candidate_date, 0.0)
            if existing_fib + task_fib <= daily_cap + 1e-9:
                break
            candidate_date += timedelta(days=1)

    days_moved = (candidate_date - today).days
    if candidate_date.year != today.year:
        new_date_str = f"{candidate_date.month}/{candidate_date.day}/{str(candidate_date.year)[-2:]}"
    else:
        new_date_str = f"{candidate_date.month}/{candidate_date.day}"

    date_match = re.search(r'(?<!\d:)\b(\d{1,2}/\d{1,2}(?:/\d{2,4})?)\b(?!\:\d{2})', raw_line)
    if date_match:
        updated_line = raw_line[:date_match.start(1)] + new_date_str + raw_line[date_match.end(1):]
    else:
        stripped = raw_line.strip()
        if stripped and stripped[0] in "!*?":
            updated_line = f"{stripped[0]} {new_date_str} {stripped[1:].strip()}"
        else:
            updated_line = f"{new_date_str} {stripped}"

    if days_moved == 1:
        message = "The task was moved to tomorrow"
    else:
        message = f"The task was moved {days_moved} days forward to {new_date_str}"

    return {
        "updated_line": updated_line,
        "days_moved": days_moved,
        "target_date": new_date_str,
        "message": message,
    }

def toggle_line_focus(file_path: str, raw_line: str) -> None:
    path = Path(file_path)
    if not path.exists():
        return

    lines = path.read_text().splitlines()
    new_lines = []
    target_clean = raw_line.strip()
    is_currently_focused = '#focus' in target_clean

    for line in lines:
        stripped = line.strip()
        cleared_line = re.sub(r'\s*#focus\b', '', line)

        if stripped == target_clean:
            if not is_currently_focused:
                new_lines.append(f"{cleared_line.rstrip()} #focus")
            else:
                new_lines.append(cleared_line)
        else:
            new_lines.append(cleared_line)

    new_lines = normalize_task_lines(new_lines)
    path.write_text("\n".join(new_lines) + "\n")

def uncomplete_task(file_path: str, completed_text: str) -> None:
    path = Path(file_path)
    if not path.exists():
        return

    lines = path.read_text().splitlines()
    target_clean = html.unescape(completed_text).strip()
    restored_line = None
    new_lines = []
    in_done_section = False

    for line in lines:
        stripped = line.strip()
        if stripped.startswith("# Done"):
            in_done_section = True
            new_lines.append(line)
            continue

        if in_done_section and restored_line is None:
            def normalize_done_body(s: str) -> str:
                s = re.sub(r'^(?:x\s*|✓\s*|[!*?]\s*)+', '', s).strip()
                s = re.sub(r'^(?<!\d:)\b\d{1,2}/\d{1,2}(?:/\d{2,4})?\b(?!\:\d{2})\s*', '', s).strip()
                return s.lower()

            candidate_body = re.sub(r'^(?:x\s*|✓\s*|[!*?]\s*)+', '', stripped).strip()
            target_body = re.sub(r'^(?:x\s*|✓\s*|[!*?]\s*)+', '', target_clean).strip()
            if (
                candidate_body.lower() == target_body.lower()
                or normalize_done_body(stripped) == normalize_done_body(target_clean)
            ):
                # Preserve original symbol if present in the # Done line
                raw_no_x = re.sub(r'^(?:x\s*|✓\s*)+', '', stripped).strip()
                if raw_no_x and raw_no_x[0] in "!*?":
                    restored_line = raw_no_x
                else:
                    restored_line = f"* {raw_no_x}"
                continue

        new_lines.append(line)

    if restored_line:
        done_idx = next(
            (i for i, l in enumerate(new_lines) if l.strip().startswith("# Done")),
            len(new_lines)
        )
        active_lines = new_lines[:done_idx]
        done_lines = new_lines[done_idx:]

        # Strip date & #focus to compare task identity for recurring tasks
        def task_signature(line_str: str) -> str:
            s = re.sub(r'^[!*?]\s*', '', line_str.strip())
            s = re.sub(r'^(?<!\d:)\b\d{1,2}/\d{1,2}(?:/\d{2,4})?\b(?!\:\d{2})\s*', '', s)
            s = re.sub(r'\s*#focus\b', '', s, flags=re.IGNORECASE)
            return re.sub(r'\s+', ' ', s).strip().lower()

        is_recurring = bool(re.search(
            r'#(?:daily|weekdays|monthly|\d+-days?|not-(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday)|(?:1st|2nd|3rd|4th|5th)-(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday))\b',
            restored_line,
            re.IGNORECASE
        ))

        if is_recurring:
            sig = task_signature(restored_line)
            # Remove the auto-spawned future copy so undoing doesn't leave two copies
            active_lines = [
                l for l in active_lines
                if task_signature(l) != sig
            ]

        if not any(l.strip().lower() == restored_line.strip().lower() for l in active_lines):
            active_lines.append(restored_line)

        final_lines = normalize_task_lines(active_lines + done_lines)
        path.write_text("\n".join(final_lines) + "\n")

def generate_step_subtasks(target_steps: int) -> list[str]:
    """Generate Zeno's paradox half-remaining walk milestones (e.g., >= 300 remaining)."""
    milestones = []
    current = 0.0
    while (target_steps - current) >= 300:
        current = current + (target_steps - current) / 2
        formatted = str(int(current)) if current.is_integer() else str(int(current * 10) / 10)
        milestones.append(f"Walk {formatted}")
    return milestones

def update_step_goal_from_weight(task_file: str, today_weight: float) -> dict | None:
    path = Path(task_file)
    if not path.exists():
        return None

    lines = path.read_text().splitlines()
    # 1. Scan # Done for (date, weight) pairs from Weigh in entries
    in_done = False
    weight_entries = []  # list of (date, weight)
    prev_step_goals = []
    pending_weigh_date = None

    for line in lines:
        stripped = line.strip()
        if stripped.startswith("# Done"):
            in_done = True
            pending_weigh_date = None
            continue
        elif stripped.startswith("#") and in_done:
            in_done = False
            pending_weigh_date = None

        if not in_done:
            continue

        if re.search(r'\bweigh\s+in\b', stripped, re.IGNORECASE):
            pending_weigh_date = parse_date(stripped)
            continue

        w_match = re.match(
            r'^(?:[xX]\s+)?(?:✓|x|X|\*|-)\s*(\d{2,3}(?:\.\d+)?)\s*(?:lbs?|lb)?\s*$',
            stripped,
        )
        if w_match and pending_weigh_date is not None:
            val = float(w_match.group(1))
            if 50 <= val <= 500:
                weight_entries.append((pending_weigh_date.date(), val))
            pending_weigh_date = None
            continue

        if re.search(r'\bwalk\b.*\bsteps\b', stripped, re.IGNORECASE):
            s_match = re.search(r'(\d{4,6})', stripped.replace(",", ""))
            if s_match:
                prev_step_goals.append(int(s_match.group(1)))

    today_date = datetime.now().date()
    prior_entries = [(d, w) for d, w in weight_entries if d < today_date]
    if not prior_entries:
        print(f"[step_goal] Skipped: no prior dated weights before {today_date} (found {weight_entries})")
        return None

    # Pick the latest date strictly before today
    # Pick the latest date strictly before today
    prior_entries.sort(key=lambda pair: pair[0])
    prev_date, prev_weight = prior_entries[-1]

    yesterday_goal = prev_step_goals[-1] if prev_step_goals else None
    if yesterday_goal is None:
        for line in lines:
            s = line.strip()
            if s.startswith("# Done"):
                break
            if s and s[0] in "!*?" and re.search(r'\bwalk\b.*\bsteps\b', s, re.IGNORECASE):
                m = re.search(r'(\d{4,6})', s.replace(",", ""))
                if m:
                    yesterday_goal = int(m.group(1))
                    break
        if yesterday_goal is None:
            yesterday_goal = 10000

    if today_weight > prev_weight:
        new_goal = yesterday_goal + 1000
        reason = f"weight up ({prev_weight} → {today_weight}): +1000"
    elif yesterday_goal > 10000:
        new_goal = max(10000, yesterday_goal - 1000)
        reason = f"weight down/same ({prev_weight} → {today_weight}): -1000"
    else:
        new_goal = yesterday_goal
        reason = f"weight down/same ({prev_weight} → {today_weight}): held at {yesterday_goal}"
        
    zeno_subtasks = generate_step_subtasks(new_goal)

    new_lines = []
    in_done = False
    updating_subtasks = False
    updated = False

    for line in lines:
        stripped = line.strip()
        if stripped.startswith("# Done"):
            in_done = True
            updating_subtasks = False
            new_lines.append(line)
            continue

        if updating_subtasks:
            if line.startswith(" ") or line.startswith("\t"):
                if stripped.startswith(">") or stripped.startswith("+"):
                    new_lines.append(line)
                continue
            else:
                updating_subtasks = False

        if not in_done and not updated and stripped and stripped[0] in "!*?":
            if re.search(r'\bwalk\b.*\bsteps\b', stripped, re.IGNORECASE):
                updated_line = re.sub(
                    r'\b\d{1,3}(?:,?\d{3})\b',
                    str(new_goal),
                    line,
                    count=1,
                )
                if updated_line == line:
                    updated_line = f"{line} {new_goal}"
                new_lines.append(updated_line)
                for step_label in zeno_subtasks:
                    new_lines.append(f"  * {step_label}")
                updating_subtasks = True
                updated = True
                continue

        new_lines.append(line)

    yesterday_goal = prev_step_goals[-1] if prev_step_goals else None
    if yesterday_goal is None:
        for line in lines:
            s = line.strip()
            if s.startswith("# Done"):
                break
            if s and s[0] in "!*?" and re.search(r'\bwalk\b.*\bsteps\b', s, re.IGNORECASE):
                m = re.search(r'(\d{4,6})', s.replace(",", ""))
                if m:
                    yesterday_goal = int(m.group(1))
                    break
        if yesterday_goal is None:
            yesterday_goal = 10000

    if updated:
        path.write_text("\n".join(new_lines) + "\n")
        return {
            "prev_weight": prev_weight,
            "today_weight": today_weight,
            "yesterday_goal": yesterday_goal,
            "new_goal": new_goal,
            "zeno_subtasks": zeno_subtasks,
            "reason": reason,
        }
    print("[step_goal] Skipped: no active #steps task line found above # Done")
    return None
           