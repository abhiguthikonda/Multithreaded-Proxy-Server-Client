# common.py
"""
Helpers for sending/receiving JSON messages over a TCP socket.

Protocol:
- Each message is a JSON string followed by a newline '\n'.
- We read until a newline, then parse as JSON.
"""

import json
import socket


def send_json(sock: socket.socket, data: dict):
    """Send a JSON message with newline terminator."""
    text = json.dumps(data) + "\n"
    sock.sendall(text.encode("utf-8"))


def recv_json(sock: socket.socket):
    """
    Receive a JSON message terminated by newline.
    Returns the parsed dict, or None if connection closed cleanly.
    """
    buffer = ""
    while True:
        chunk = sock.recv(4096)
        if not chunk:
            # Connection closed
            if buffer:
                # Something was partially received; treat as error
                raise ConnectionError("Connection closed unexpectedly.")
            return None

        buffer += chunk.decode("utf-8")
        if "\n" in buffer:
            line, _rest = buffer.split("\n", 1)
            return json.loads(line)
