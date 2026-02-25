# auth.py
"""
Simple JSON-based authentication module.
Stores users in users.json as:
{
  "users": [
    {"username": "admin", "password": "admin123", "role": "admin"},
    {"username": "user", "password": "user123", "role": "user"}
  ]
}
"""

import json
import os
from config import USERS_FILE


def _create_default_users():
    """Create a default users.json file if it doesn't exist."""
    default_data = {
        "users": [
            {"username": "admin", "password": "admin123", "role": "admin"},
            {"username": "user", "password": "user123", "role": "user"}
        ]
    }
    with open(USERS_FILE, "w", encoding="utf-8") as f:
        json.dump(default_data, f, indent=2)


def load_users():
    """Load user list from JSON file."""
    if not os.path.exists(USERS_FILE):
        _create_default_users()

    with open(USERS_FILE, "r", encoding="utf-8") as f:
        data = json.load(f)

    return data.get("users", [])


def authenticate(username: str, password: str):
    """
    Authenticate user. If valid, return role ('admin' or 'user').
    If invalid, return None.
    """
    users = load_users()
    for user in users:
        if user.get("username") == username and user.get("password") == password:
            return user.get("role")
    return None
