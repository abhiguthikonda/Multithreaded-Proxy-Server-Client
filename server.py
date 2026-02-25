# server.py
"""
Multi-threaded proxy server.

Features:
- Accepts multiple concurrent client connections.
- Per-connection login (admin or user).
- For 'fetch_url' action, fetches external HTTP/HTTPS content and returns it.
- Logs every request with username + timestamp + URL.
- Admin-only actions:
    - get_all_logs
    - get_active_clients
    - shutdown_server
"""

import socket
import threading
from urllib.request import urlopen, Request
from urllib.error import URLError, HTTPError

from config import HOST, PORT
from auth import authenticate
from logger import init_logging, log_request, log_event, read_all_requests, read_requests_for_user
from common import send_json, recv_json

# Track active clients: {thread_name: {"addr": (ip, port), "username": ..., "role": ...}}
ACTIVE_CLIENTS = {}
ACTIVE_CLIENTS_LOCK = threading.Lock()

# Global flag for server shutdown
SHUTDOWN = False


def add_active_client(thread_name, addr, username=None, role=None):
    with ACTIVE_CLIENTS_LOCK:
        ACTIVE_CLIENTS[thread_name] = {
            "addr": f"{addr[0]}:{addr[1]}",
            "username": username,
            "role": role
        }


def update_active_client(thread_name, username, role):
    with ACTIVE_CLIENTS_LOCK:
        if thread_name in ACTIVE_CLIENTS:
            ACTIVE_CLIENTS[thread_name]["username"] = username
            ACTIVE_CLIENTS[thread_name]["role"] = role


def remove_active_client(thread_name):
    with ACTIVE_CLIENTS_LOCK:
        ACTIVE_CLIENTS.pop(thread_name, None)


def get_active_clients_snapshot():
    with ACTIVE_CLIENTS_LOCK:
        # Return a copy so we don't expose internal dict
        return dict(ACTIVE_CLIENTS)


def fetch_url_content(url: str) -> str:
    """
    Fetch URL content using urllib.
    Returns HTML content as string (UTF-8).
    Raises an exception on error.
    """
    # Add User-Agent to avoid some servers rejecting request
    req = Request(url, headers={"User-Agent": "SimpleProxyCLI/1.0"})
    with urlopen(req, timeout=10) as response:
        # We assume HTML/text content
        data = response.read()
        # Decode as utf-8 with errors ignored
        return data.decode("utf-8", errors="ignore")


def handle_client(conn: socket.socket, addr):
    """
    Per-connection thread.
    Handles:
    - login
    - repeated actions until client quits or disconnects.
    """
    global SHUTDOWN

    thread_name = threading.current_thread().name
    add_active_client(thread_name, addr)

    log_event(f"New connection from {addr[0]}:{addr[1]}")

    username = None
    role = None

    try:
        # ---- LOGIN PHASE ----
        login_msg = recv_json(conn)
        if login_msg is None:
            return

        if login_msg.get("action") != "login":
            send_json(conn, {"status": "error", "message": "First message must be 'login'."})
            return

        username = login_msg.get("username", "")
        password = login_msg.get("password", "")

        role = authenticate(username, password)
        if role is None:
            send_json(conn, {"status": "error", "message": "Invalid username or password."})
            return

        update_active_client(thread_name, username, role)
        send_json(conn, {"status": "ok", "message": "Login successful.", "role": role})
        log_event(f"User '{username}' logged in as {role}.")

        # ---- MAIN LOOP ----
        while True:
            msg = recv_json(conn)
            if msg is None:
                # Client disconnected
                break

            action = msg.get("action")

            if action == "fetch_url":
                url = msg.get("url", "").strip()
                if not url:
                    send_json(conn, {"status": "error", "message": "URL cannot be empty."})
                    continue

                # Basic sanitization: ensure scheme
                if not (url.startswith("http://") or url.startswith("https://")):
                    url = "http://" + url

                try:
                    content = fetch_url_content(url)
                    log_request(username, url)
                    send_json(conn, {
                        "status": "ok",
                        "url": url,
                        "content": content
                    })
                except HTTPError as e:
                    send_json(conn, {
                        "status": "error",
                        "message": f"HTTP error: {e.code} {e.reason}"
                    })
                except URLError as e:
                    send_json(conn, {
                        "status": "error",
                        "message": f"Network error: {e.reason}"
                    })
                except Exception as e:
                    send_json(conn, {
                        "status": "error",
                        "message": f"Unexpected error: {e}"
                    })

            elif action == "get_my_history":
                history = read_requests_for_user(username)
                send_json(conn, {"status": "ok", "history": history})

            elif action == "get_all_logs":
                if role != "admin":
                    send_json(conn, {"status": "error", "message": "Permission denied (admin only)."})
                    continue
                all_logs = read_all_requests()
                send_json(conn, {"status": "ok", "history": all_logs})

            elif action == "get_active_clients":
                if role != "admin":
                    send_json(conn, {"status": "error", "message": "Permission denied (admin only)."})
                    continue
                snapshot = get_active_clients_snapshot()
                send_json(conn, {"status": "ok", "clients": snapshot})

            elif action == "shutdown_server":
                if role != "admin":
                    send_json(conn, {"status": "error", "message": "Permission denied (admin only)."})
                    continue
                send_json(conn, {"status": "ok", "message": "Server will shut down."})
                log_event(f"Shutdown requested by admin '{username}'.")
                # Set global shutdown flag
                SHUTDOWN = True
                break

            elif action == "quit":
                send_json(conn, {"status": "ok", "message": "Goodbye!"})
                break

            else:
                send_json(conn, {"status": "error", "message": f"Unknown action: {action}"})

    except ConnectionError:
        log_event(f"Connection error with {addr[0]}:{addr[1]}")
    except Exception as e:
        log_event(f"Exception in client handler: {e}")
    finally:
        remove_active_client(thread_name)
        conn.close()
        log_event(f"Connection closed for {addr[0]}:{addr[1]}")


def start_server():
    """
    Main server loop:
    - Bind socket
    - Accept connections until SHUTDOWN is set True
    - Spawn a thread per client
    """
    global SHUTDOWN

    init_logging()
    log_event("Server starting...")

    server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server_socket.bind((HOST, PORT))
    server_socket.listen(5)
    server_socket.settimeout(1.0)  # So we can periodically check SHUTDOWN

    log_event(f"Server listening on {HOST}:{PORT}")
    print(f"[SERVER] Listening on {HOST}:{PORT}")

    try:
        while not SHUTDOWN:
            try:
                conn, addr = server_socket.accept()
            except socket.timeout:
                continue

            # Start a new thread per client
            t = threading.Thread(target=handle_client, args=(conn, addr), daemon=True)
            t.start()

    finally:
        server_socket.close()
        log_event("Server shutting down.")
        print("[SERVER] Shutting down.")


if __name__ == "__main__":
    start_server()
