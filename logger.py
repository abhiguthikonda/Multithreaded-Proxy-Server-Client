# logger.py
"""
Request and event logging.
Each log line is a JSON object on its own line.
"""

import json
import os
import threading
from datetime import datetime
from config import REQUEST_LOG_FILE

_log_lock = threading.Lock()


def init_logging():
    """Ensure the log file exists."""
    if not os.path.exists(REQUEST_LOG_FILE):
        with open(REQUEST_LOG_FILE, "w", encoding="utf-8"):
            pass  # Just create the file


def log_request(username: str, url: str):
    """Log a user URL request."""
    entry = {
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "type": "request",
        "username": username,
        "url": url
    }
    _write_log_entry(entry)


def log_event(message: str):
    """Log a server event (start/stop/errors etc.)."""
    entry = {
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "type": "event",
        "message": message
    }
    _write_log_entry(entry)


def _write_log_entry(entry: dict):
    """Thread-safe write to log file."""
    with _log_lock:
        with open(REQUEST_LOG_FILE, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry) + "\n")


def read_all_requests():
    """Return list of ALL request log entries (type == 'request')."""
    entries = []
    if not os.path.exists(REQUEST_LOG_FILE):
        return entries

    with _log_lock:
        with open(REQUEST_LOG_FILE, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if obj.get("type") == "request":
                    entries.append(obj)

    return entries


def read_requests_for_user(username: str):
    """Filter logs for a single username."""
    all_entries = read_all_requests()
    return [e for e in all_entries if e.get("username") == username]
