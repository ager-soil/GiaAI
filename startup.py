"""Local startup greeting helpers for Gia."""
from datetime import datetime


def greeting_for_local_time(now=None):
    """Choose a greeting from the computer's local clock."""
    current = now or datetime.now().astimezone()
    hour = current.hour
    if 5 <= hour < 12:
        return "Good morning, sir."
    if 12 <= hour < 17:
        return "Good afternoon, sir."
    if 17 <= hour < 21:
        return "Good evening, sir."
    return "Good night, sir."
