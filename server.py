"""
server.py - Secure Multi-Client TCP Server
Assignment 7: Secure Network Application Development Using TCP

Implements:
  Task 1: User Authentication
  Task 2: Secure Password Storage (SHA-256)
  Task 3: Duplicate Login Prevention
  Task 4: Input Validation
  Task 5: Failed Login Protection (5 attempts -> temporary lockout)
  Task 6: Session Management (logout, inactivity timeout) & Secure Logging

Protocol (simple, line-delimited JSON over TCP):
  Client -> Server:
    {"cmd": "LOGIN", "username": "...", "password": "..."}
    {"cmd": "MSG", "text": "..."}
    {"cmd": "LOGOUT"}
  Server -> Client:
    {"status": "OK"/"ERROR", "cmd": "...", "message": "..."}

Run:  python3 server.py
"""

import socket
import threading
import hashlib
import json
import re
import time
import os
from datetime import datetime

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
HOST = "0.0.0.0"
PORT = 5000

USERS_FILE = "users.json"
LOG_FILE = "security_log.txt"

MAX_MESSAGE_SIZE = 1024          # bytes, Task 4
USERNAME_REGEX = re.compile(r"^[A-Za-z0-9_]{3,20}$")   # Task 4
MAX_FAILED_ATTEMPTS = 5          # Task 5
LOCKOUT_SECONDS = 60             # Task 5: lock account for 60s after 5 fails
INACTIVITY_TIMEOUT = 120         # Task 6: seconds of inactivity before auto-logout
SUPPORTED_COMMANDS = {"LOGIN", "LOGOUT", "MSG"}   # Task 4

# ---------------------------------------------------------------------------
# Shared state (protected by locks) - Task 3 & 5 & 6
# ---------------------------------------------------------------------------
state_lock = threading.Lock()
logged_in_users = {}      # username -> client_id  (duplicate login prevention)
failed_attempts = {}      # username -> {"count": int, "locked_until": timestamp}
sessions = {}             # client_id -> {"username": str, "last_activity": ts}


# ---------------------------------------------------------------------------
# Secure logging (Task 6) - never log passwords
# ---------------------------------------------------------------------------
log_lock = threading.Lock()

def secure_log(event_type, username, detail=""):
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{ts}] {event_type} | user={username} | {detail}"
    with log_lock:
        with open(LOG_FILE, "a") as f:
            f.write(line + "\n")
    print(line)


# ---------------------------------------------------------------------------
# User database helpers (Task 2 - SHA-256 hashing)
# ---------------------------------------------------------------------------
def load_users():
    if not os.path.exists(USERS_FILE):
        secure_log("SERVER", "-", f"{USERS_FILE} not found, starting with empty user DB")
        return {}
    with open(USERS_FILE, "r") as f:
        return json.load(f)

def hash_password(password: str) -> str:
    return hashlib.sha256(password.encode("utf-8")).hexdigest()

USERS = load_users()   # {"username": "sha256hash", ...}


# ---------------------------------------------------------------------------
# Input validation (Task 4)
# ---------------------------------------------------------------------------
def validate_username(username):
    if not isinstance(username, str):
        return False
    return bool(USERNAME_REGEX.match(username))

def validate_password(password):
    if not isinstance(password, str):
        return False
    return 1 <= len(password) <= 64      # non-empty, reasonable max length

def validate_message_text(text):
    if not isinstance(text, str):
        return False
    return 0 < len(text.encode("utf-8")) <= MAX_MESSAGE_SIZE


# ---------------------------------------------------------------------------
# Failed login / lockout helpers (Task 5)
# ---------------------------------------------------------------------------
def is_locked(username):
    with state_lock:
        info = failed_attempts.get(username)
        if not info:
            return False, 0
        if info["count"] >= MAX_FAILED_ATTEMPTS:
            remaining = info["locked_until"] - time.time()
            if remaining > 0:
                return True, int(remaining)
            else:
                # lockout expired, reset counter
                failed_attempts[username] = {"count": 0, "locked_until": 0}
                return False, 0
    return False, 0

def register_failed_attempt(username):
    with state_lock:
        info = failed_attempts.setdefault(username, {"count": 0, "locked_until": 0})
        info["count"] += 1
        if info["count"] >= MAX_FAILED_ATTEMPTS:
            info["locked_until"] = time.time() + LOCKOUT_SECONDS

def reset_failed_attempts(username):
    with state_lock:
        failed_attempts[username] = {"count": 0, "locked_until": 0}


# ---------------------------------------------------------------------------
# Session helpers (Task 3 & 6)
# ---------------------------------------------------------------------------
def try_login(username, client_id):
    """Returns True and registers session if username not already logged in."""
    with state_lock:
        if username in logged_in_users:
            return False
        logged_in_users[username] = client_id
        sessions[client_id] = {"username": username, "last_activity": time.time()}
        return True

def do_logout(client_id):
    with state_lock:
        info = sessions.pop(client_id, None)
        if info:
            logged_in_users.pop(info["username"], None)
            return info["username"]
    return None

def touch_session(client_id):
    with state_lock:
        if client_id in sessions:
            sessions[client_id]["last_activity"] = time.time()

def get_username(client_id):
    with state_lock:
        info = sessions.get(client_id)
        return info["username"] if info else None


# ---------------------------------------------------------------------------
# Inactivity monitor thread (Task 6)
# ---------------------------------------------------------------------------
client_sockets = {}   # client_id -> socket object, used for forced disconnects

def inactivity_monitor():
    while True:
        time.sleep(10)
        now = time.time()
        to_kick = []
        with state_lock:
            for cid, info in sessions.items():
                if now - info["last_activity"] > INACTIVITY_TIMEOUT:
                    to_kick.append((cid, info["username"]))
        for cid, uname in to_kick:
            secure_log("SESSION_TIMEOUT", uname, f"client_id={cid}")
            sock = client_sockets.get(cid)
            if sock:
                try:
                    send_json(sock, {"status": "TIMEOUT", "cmd": "LOGOUT",
                                      "message": "Session timed out due to inactivity."})
                    sock.close()
                except OSError:
                    pass
            do_logout(cid)


# ---------------------------------------------------------------------------
# Networking helpers
# ---------------------------------------------------------------------------
def send_json(sock, obj):
    data = (json.dumps(obj) + "\n").encode("utf-8")
    sock.sendall(data)

def recv_lines(sock):
    """Generator that yields one decoded JSON line at a time from a socket."""
    buffer = b""
    while True:
        chunk = sock.recv(4096)
        if not chunk:
            break
        buffer += chunk
        while b"\n" in buffer:
            line, buffer = buffer.split(b"\n", 1)
            if line:
                yield line.decode("utf-8", errors="replace")


# ---------------------------------------------------------------------------
# Client handler thread
# ---------------------------------------------------------------------------
def handle_client(conn, addr):
    client_id = f"{addr[0]}:{addr[1]}"
    client_sockets[client_id] = conn
    authenticated_user = None
    secure_log("CONNECT", "-", f"client_id={client_id}")

    try:
        for line in recv_lines(conn):
            # Oversized raw message guard (Task 4)
            if len(line.encode("utf-8")) > MAX_MESSAGE_SIZE:
                send_json(conn, {"status": "ERROR", "cmd": "MSG",
                                  "message": "Message too large."})
                secure_log("INVALID_INPUT", authenticated_user or "-", "oversized message")
                continue

            try:
                msg = json.loads(line)
            except json.JSONDecodeError:
                send_json(conn, {"status": "ERROR", "cmd": "UNKNOWN",
                                  "message": "Malformed request."})
                continue

            cmd = msg.get("cmd", "")

            # Reject unsupported commands (Task 4)
            if cmd not in SUPPORTED_COMMANDS:
                send_json(conn, {"status": "ERROR", "cmd": cmd,
                                  "message": "Unsupported command."})
                secure_log("INVALID_INPUT", authenticated_user or "-", f"unsupported cmd={cmd}")
                continue

            # ---------------- LOGIN ----------------
            if cmd == "LOGIN":
                username = msg.get("username", "")
                password = msg.get("password", "")

                if not validate_username(username):
                    send_json(conn, {"status": "ERROR", "cmd": "LOGIN",
                                      "message": "Invalid username format."})
                    secure_log("INVALID_INPUT", username, "invalid username format")
                    continue

                if not validate_password(password):
                    send_json(conn, {"status": "ERROR", "cmd": "LOGIN",
                                      "message": "Password cannot be empty."})
                    secure_log("INVALID_INPUT", username, "empty/invalid password")
                    continue

                locked, remaining = is_locked(username)
                if locked:
                    send_json(conn, {"status": "ERROR", "cmd": "LOGIN",
                                      "message": f"Account locked. Try again in {remaining}s."})
                    secure_log("LOGIN_BLOCKED", username, f"locked, {remaining}s remaining")
                    continue

                stored_hash = USERS.get(username)
                if stored_hash is None or stored_hash != hash_password(password):
                    register_failed_attempt(username)
                    send_json(conn, {"status": "ERROR", "cmd": "LOGIN",
                                      "message": "Invalid username or password."})
                    secure_log("LOGIN_FAILED", username, "bad credentials")
                    continue

                # Credentials correct - check duplicate login (Task 3)
                if not try_login(username, client_id):
                    send_json(conn, {"status": "ERROR", "cmd": "LOGIN",
                                      "message": "User already logged in elsewhere."})
                    secure_log("DUPLICATE_LOGIN_BLOCKED", username, f"client_id={client_id}")
                    continue

                reset_failed_attempts(username)
                authenticated_user = username
                send_json(conn, {"status": "OK", "cmd": "LOGIN",
                                  "message": f"Welcome {username}!"})
                secure_log("LOGIN_SUCCESS", username, f"client_id={client_id}")
                continue

            # From here on, all commands require authentication
            if authenticated_user is None:
                send_json(conn, {"status": "ERROR", "cmd": cmd,
                                  "message": "You must log in first."})
                continue

            touch_session(client_id)

            # ---------------- MSG ----------------
            if cmd == "MSG":
                text = msg.get("text", "")
                if not validate_message_text(text):
                    send_json(conn, {"status": "ERROR", "cmd": "MSG",
                                      "message": "Invalid or oversized message."})
                    secure_log("INVALID_INPUT", authenticated_user, "bad MSG payload")
                    continue

                secure_log("MSG", authenticated_user, f"len={len(text)}")
                # Echo / broadcast logic - simple echo-back with ack for this assignment
                send_json(conn, {"status": "OK", "cmd": "MSG",
                                  "message": f"Server received: {text}"})
                continue

            # ---------------- LOGOUT ----------------
            if cmd == "LOGOUT":
                do_logout(client_id)
                send_json(conn, {"status": "OK", "cmd": "LOGOUT",
                                  "message": "Logged out successfully."})
                secure_log("LOGOUT", authenticated_user, f"client_id={client_id}")
                authenticated_user = None
                continue

    except (ConnectionResetError, BrokenPipeError):
        pass
    finally:
        uname = do_logout(client_id)
        client_sockets.pop(client_id, None)
        secure_log("DISCONNECT", uname or authenticated_user or "-", f"client_id={client_id}")
        conn.close()


# ---------------------------------------------------------------------------
# Main server loop
# ---------------------------------------------------------------------------
def main():
    threading.Thread(target=inactivity_monitor, daemon=True).start()

    server_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server_sock.bind((HOST, PORT))
    server_sock.listen(10)
    secure_log("SERVER", "-", f"Listening on {HOST}:{PORT}")
    print(f"[*] Server listening on {HOST}:{PORT} ...")

    try:
        while True:
            conn, addr = server_sock.accept()
            threading.Thread(target=handle_client, args=(conn, addr), daemon=True).start()
    except KeyboardInterrupt:
        secure_log("SERVER", "-", "Shutting down")
        server_sock.close()


if __name__ == "__main__":
    main()
