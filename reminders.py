"""Persistent reminders and Windows Task Scheduler integration for Gia."""

import html
from contextlib import contextmanager
import os
import re
import sqlite3
import subprocess
import sys
import tempfile
import uuid
from datetime import datetime
from pathlib import Path

from dateparser.search import search_dates


MEMORY_ROOT = Path(
    os.getenv("LOCALAPPDATA") or (Path.home() / ".local" / "share")
) / "Gia"
REMINDER_DB = MEMORY_ROOT / "gia_memory.sqlite3"
PROJECT_ROOT = Path(__file__).resolve().parent
RUNNER_PATH = PROJECT_ROOT / "gia_reminder_runner.py"


def _connect():
    MEMORY_ROOT.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(str(REMINDER_DB), timeout=15)
    connection.row_factory = sqlite3.Row
    connection.execute("""
        CREATE TABLE IF NOT EXISTS reminders (
            id TEXT PRIMARY KEY,
            title TEXT NOT NULL,
            due_at TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'pending'
                CHECK(status IN ('pending', 'completed', 'cancelled', 'fired')),
            created_at TEXT NOT NULL,
            notified_at TEXT
        )
    """)
    connection.commit()
    return connection


@contextmanager
def _database():
    """Commit successful transactions and always close the SQLite connection."""
    connection = _connect()
    try:
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def parse_reminder_text(text, now=None):
    """Extract a reminder title and an explicit future date/time from text."""
    raw = (text or "").strip()
    if not raw:
        raise ValueError("Tell Gia what you want to be reminded about and when.")

    now = now or datetime.now().astimezone()
    matches = search_dates(
        raw,
        languages=["en"],
        settings={
            "PREFER_DATES_FROM": "future",
            "RELATIVE_BASE": now.replace(tzinfo=None),
            "RETURN_AS_TIMEZONE_AWARE": False,
        },
    )
    if not matches:
        raise ValueError(
            "I couldn't identify the date and time. Try something like "
            "'Remind me to call Rahul tomorrow at 9 AM'."
        )

    matched_text, due_naive = max(matches, key=lambda item: len(item[0]))
    # A date without a clock time is too ambiguous for a timed notification.
    has_clock_time = bool(re.search(
        r"\b(?:at|@)\s*\d{1,2}(?::\d{2})?\s*(?:a\.?m\.?|p\.?m\.?)?\b"
        r"|\b(?:midnight|noon|morning|afternoon|evening|tonight)\b",
        raw,
        re.IGNORECASE,
    ))
    if not has_clock_time:
        raise ValueError(
            "Please include a time as well, for example 'tomorrow at 9 AM'."
        )

    title = raw.replace(matched_text, " ")
    title = re.sub(
        r"^\s*(?:hey\s+)?(?:gia[, ]*)?(?:please\s+)?"
        r"(?:remind\s+me\s+to|remind\s+me|set\s+a\s+reminder\s+to|"
        r"create\s+a\s+reminder\s+to|reminder\s+for)\s*",
        "",
        title,
        flags=re.IGNORECASE,
    )
    title = re.sub(r"\b(?:at|on|by)\s*$", "", title, flags=re.IGNORECASE)
    title = re.sub(r"\s+", " ", title).strip(" ,.-")
    if not title:
        raise ValueError("What should the reminder say? Include a short task.")

    due = due_naive.replace(tzinfo=now.tzinfo)
    if due <= now:
        raise ValueError("That time has already passed. Please choose a future time.")
    return title, due


def _task_name(reminder_id):
    return "GiaReminder-" + reminder_id


def _task_xml(reminder_id, due_at):
    due = datetime.fromisoformat(due_at).astimezone()
    start = due.strftime("%Y-%m-%dT%H:%M:%S")
    python_exe = Path(sys.executable)
    pythonw = python_exe.with_name("pythonw.exe")
    executable = pythonw if os.name == "nt" and pythonw.exists() else python_exe
    arguments = f'"{RUNNER_PATH}" --reminder-id {reminder_id}'
    return f"""<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.4" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo><Description>Gia reminder {reminder_id}</Description></RegistrationInfo>
  <Triggers><TimeTrigger><StartBoundary>{start}</StartBoundary><Enabled>true</Enabled></TimeTrigger></Triggers>
  <Principals><Principal id="Author"><UserId>{html.escape(subprocess.run(["whoami"], capture_output=True, text=True, check=True).stdout.strip())}</UserId><LogonType>InteractiveToken</LogonType><RunLevel>LeastPrivilege</RunLevel></Principal></Principals>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <AllowHardTerminate>true</AllowHardTerminate>
    <StartWhenAvailable>true</StartWhenAvailable>
    <RunOnlyIfNetworkAvailable>false</RunOnlyIfNetworkAvailable>
    <Enabled>true</Enabled>
    <Hidden>false</Hidden>
    <ExecutionTimeLimit>PT5M</ExecutionTimeLimit>
    <DeleteExpiredTaskAfter>PT1H</DeleteExpiredTaskAfter>
  </Settings>
  <Actions Context="Author"><Exec><Command>{html.escape(str(executable))}</Command><Arguments>{html.escape(arguments)}</Arguments><WorkingDirectory>{html.escape(str(PROJECT_ROOT))}</WorkingDirectory></Exec></Actions>
</Task>"""


def _schedule_windows_task(reminder_id, due_at):
    if os.name != "nt":
        raise RuntimeError("Background reminders currently require Windows.")
    xml_text = _task_xml(reminder_id, due_at)
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-16", suffix=".xml", delete=False
    ) as temp_file:
        temp_file.write(xml_text)
        xml_path = temp_file.name
    try:
        result = subprocess.run(
            ["schtasks", "/Create", "/TN", _task_name(reminder_id),
             "/XML", xml_path, "/F"],
            capture_output=True, text=True, timeout=20, check=False,
        )
        if result.returncode:
            detail = (result.stderr or result.stdout).strip()
            raise RuntimeError(
                "Windows could not schedule this reminder. " + detail
            )
    finally:
        try:
            os.unlink(xml_path)
        except OSError:
            pass


def create_reminder(title, due_at):
    """Save a reminder and register its independent Windows scheduled task."""
    reminder_id = uuid.uuid4().hex
    due = due_at.astimezone()
    if due <= datetime.now().astimezone():
        raise ValueError("Choose a future date and time.")
    due_text = due.isoformat()
    with _database() as connection:
        connection.execute(
            "INSERT INTO reminders (id, title, due_at, created_at) "
            "VALUES (?, ?, ?, ?)",
            (reminder_id, title.strip(), due_text, datetime.now().astimezone().isoformat()),
        )
    try:
        _schedule_windows_task(reminder_id, due_text)
    except Exception:
        with _database() as connection:
            connection.execute("DELETE FROM reminders WHERE id = ?", (reminder_id,))
        raise
    return reminder_id


def list_reminders(include_finished=False):
    with _database() as connection:
        if include_finished:
            rows = connection.execute(
                "SELECT * FROM reminders ORDER BY due_at"
            ).fetchall()
        else:
            rows = connection.execute(
                "SELECT * FROM reminders WHERE status = 'pending' ORDER BY due_at"
            ).fetchall()
    return [dict(row) for row in rows]


def _delete_task(reminder_id):
    if os.name != "nt":
        return
    subprocess.run(
        ["schtasks", "/Delete", "/TN", _task_name(reminder_id), "/F"],
        capture_output=True, text=True, timeout=15, check=False,
    )


def complete_reminder(reminder_id):
    with _database() as connection:
        connection.execute(
            "UPDATE reminders SET status = 'completed' "
            "WHERE id = ? AND status = 'pending'", (reminder_id,)
        )
    _delete_task(reminder_id)


def cancel_reminder(reminder_id):
    with _database() as connection:
        connection.execute(
            "UPDATE reminders SET status = 'cancelled' "
            "WHERE id = ? AND status = 'pending'", (reminder_id,)
        )
    _delete_task(reminder_id)


def deliver_reminder(reminder_id):
    """Display a Windows toast and mark the reminder as delivered."""
    with _database() as connection:
        row = connection.execute(
            "SELECT title, status FROM reminders WHERE id = ?", (reminder_id,)
        ).fetchone()
        if not row or row["status"] != "pending":
            return False
    from winotify import Notification
    toast = Notification(
        app_id="Gia Personal Assistant",
        title="Gia reminder",
        msg=row["title"],
        duration="long",
    )
    toast.show()

    with _database() as connection:
        connection.execute(
            "UPDATE reminders SET status = 'fired', notified_at = ? "
            "WHERE id = ? AND status = 'pending'",
            (datetime.now().astimezone().isoformat(), reminder_id),
        )
    return True
