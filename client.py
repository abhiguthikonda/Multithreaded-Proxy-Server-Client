# client.py
"""
CLI client for the proxy server.

Features:
- Login as admin or user.
- Menu-based interface.
- User:
    - Fetch URL
    - View own history
    - Quit
- Admin:
    - Fetch URL
    - View own history
    - View all request logs
    - View active clients
    - Shutdown server
    - Quit
- Can display content in console and/or save to HTML.
"""

import socket
import getpass
from urllib.parse import urlparse

from config import HOST, PORT
from common import send_json, recv_json


def login(sock):
    """Handle login flow from CLI."""
    print("=== Login ===")
    username = input("Username: ").strip()
    password = getpass.getpass("Password: ").strip()

    send_json(sock, {
        "action": "login",
        "username": username,
        "password": password
    })

    response = recv_json(sock)
    if not response:
        print("No response from server.")
        return None, None

    if response.get("status") != "ok":
        print("Login failed:", response.get("message", "Unknown error"))
        return None, None

    role = response.get("role")
    print(f"Login successful! Role: {role}")
    return username, role


def ask_display_and_save(content: str, url: str):
    """Ask user whether to print content and/or save to HTML."""
    print("\nContent fetched successfully.")

    choice = input("Display content in console? (y/n): ").strip().lower()
    if choice == "y":
        print("\n----- BEGIN CONTENT -----")
        # To avoid flooding terminal, print only first part with option
        max_chars = 2000
        if len(content) > max_chars:
            print(content[:max_chars])
            print("... [content truncated]")
        else:
            print(content)
        print("------ END CONTENT ------\n")

    choice = input("Save content to HTML file? (y/n): ").strip().lower()
    if choice == "y":
        default_name = derive_html_filename(url)
        custom = input(f"Enter filename (leave blank for '{default_name}'): ").strip()
        if not custom:
            filename = default_name
        else:
            if not custom.lower().endswith(".html"):
                filename = custom + ".html"
            else:
                filename = custom

        try:
            with open(filename, "w", encoding="utf-8") as f:
                f.write(content)
            print(f"Saved HTML content to '{filename}'")
        except Exception as e:
            print(f"Error saving file: {e}")


def derive_html_filename(url: str) -> str:
    """Generate a meaningful .html filename from URL."""
    parsed = urlparse(url)
    domain = parsed.netloc or "output"
    safe = domain.replace(":", "_").replace("/", "_")
    if not safe.lower().endswith(".html"):
        safe = safe + ".html"
    return safe


def fetch_url_flow(sock):
    url = input("Enter URL (include http/https or just domain): ").strip()
    if not url:
        print("URL cannot be empty.")
        return

    send_json(sock, {"action": "fetch_url", "url": url})
    response = recv_json(sock)
    if not response:
        print("No response from server.")
        return

    if response.get("status") != "ok":
        print("Error from server:", response.get("message"))
        return

    content = response.get("content", "")
    url_used = response.get("url", url)
    ask_display_and_save(content, url_used)


def view_my_history(sock):
    send_json(sock, {"action": "get_my_history"})
    response = recv_json(sock)
    if not response or response.get("status") != "ok":
        print("Error getting history:", response.get("message") if response else "No response")
        return

    history = response.get("history", [])
    if not history:
        print("No history yet.")
        return

    print("\n=== Your Request History ===")
    for i, entry in enumerate(history, start=1):
        print(f"{i}. [{entry.get('timestamp')}] {entry.get('url')}")
    print("============================\n")


def admin_view_all_logs(sock):
    send_json(sock, {"action": "get_all_logs"})
    response = recv_json(sock)
    if not response or response.get("status") != "ok":
        print("Error getting logs:", response.get("message") if response else "No response")
        return

    history = response.get("history", [])
    if not history:
        print("No logs yet.")
        return

    print("\n=== All Request Logs ===")
    for i, entry in enumerate(history, start=1):
        print(f"{i}. [{entry.get('timestamp')}] {entry.get('username')} -> {entry.get('url')}")
    print("========================\n")


def admin_view_active_clients(sock):
    send_json(sock, {"action": "get_active_clients"})
    response = recv_json(sock)
    if not response or response.get("status") != "ok":
        print("Error getting active clients:", response.get("message") if response else "No response")
        return

    clients = response.get("clients", {})
    if not clients:
        print("No active clients.")
        return

    print("\n=== Active Clients ===")
    for thread_name, info in clients.items():
        print(
            f"{thread_name} | "
            f"Addr: {info.get('addr')} | "
            f"User: {info.get('username')} | "
            f"Role: {info.get('role')}"
        )
    print("======================\n")


def admin_shutdown_server(sock):
    confirm = input("Are you sure you want to shutdown the server? (y/n): ").strip().lower()
    if confirm != "y":
        return

    send_json(sock, {"action": "shutdown_server"})
    response = recv_json(sock)
    if response:
        print("Server response:", response.get("message", "No message"))
    else:
        print("No response from server (it may already be shutting down).")


def main():
    print("Connecting to server...")
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        sock.connect((HOST, PORT))
    except Exception as e:
        print(f"Could not connect to server at {HOST}:{PORT} - {e}")
        return

    username, role = login(sock)
    if not username:
        sock.close()
        return

    # ---- MENU LOOP ----
    try:
        if role == "admin":
            while True:
                print("\n=== Admin Menu ===")
                print("1. Fetch URL")
                print("2. View my request history")
                print("3. View ALL request logs")
                print("4. View active clients")
                print("5. Shutdown server")
                print("6. Quit")
                choice = input("Enter choice: ").strip()

                if choice == "1":
                    fetch_url_flow(sock)
                elif choice == "2":
                    view_my_history(sock)
                elif choice == "3":
                    admin_view_all_logs(sock)
                elif choice == "4":
                    admin_view_active_clients(sock)
                elif choice == "5":
                    admin_shutdown_server(sock)
                elif choice == "6":
                    send_json(sock, {"action": "quit"})
                    resp = recv_json(sock)
                    if resp:
                        print(resp.get("message", "Goodbye!"))
                    break
                else:
                    print("Invalid choice. Try again.")

        else:  # Regular user
            while True:
                print("\n=== User Menu ===")
                print("1. Fetch URL")
                print("2. View my request history")
                print("3. Quit")
                choice = input("Enter choice: ").strip()

                if choice == "1":
                    fetch_url_flow(sock)
                elif choice == "2":
                    view_my_history(sock)
                elif choice == "3":
                    send_json(sock, {"action": "quit"})
                    resp = recv_json(sock)
                    if resp:
                        print(resp.get("message", "Goodbye!"))
                    break
                else:
                    print("Invalid choice. Try again.")
    finally:
        sock.close()


if __name__ == "__main__":
    main()
