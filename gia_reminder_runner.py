"""Entry point launched by Windows Task Scheduler for a due Gia reminder."""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from reminders import deliver_reminder


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--reminder-id", required=True)
    args = parser.parse_args()
    deliver_reminder(args.reminder_id)


if __name__ == "__main__":
    main()
