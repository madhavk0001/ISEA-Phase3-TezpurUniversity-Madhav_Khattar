#!/usr/bin/env python3
"""
server.py - Zero-Dependency TCP Server for Mininet Video Demonstration
"""

import socket
import threading
import hashlib
import json
import time

# --- HARDCODED CONFIGURATION ---
HOST = "0.0.0.0"  # Listen on ALL network interfaces in Mininet
PORT = 5000

# --- HARDCODED CREDENTIALS (pass123 for all users) ---
PASS123_HASH = "ef92b778bafe771e89245b89ecbc08a44a4e166c06659911881f383d4473e94f"

USERS = {
    "alice": PASS123_HASH,
    "bob": PASS123_HASH,
    "charlie": PASS123_HASH,
    "david": PASS123_HASH,
    "eve": PASS123_HASH
}

# Shared state
state_lock = threading.Lock()
logged_in_users = {}   # username -> client_id
sessions = {}          # client_id -> {"username": str, "last_activity": ts}
client_sockets = {}    # client_id -> socket object


def hash_password(password: str) -> str:
    return hashlib.sha256(password.encode("utf-8")).hexdigest()


def send_json(sock, obj):
    data = (json.dumps(obj) + "\n").encode("utf-8")
    try:
        sock.sendall(data)
    except OSError:
        pass


def broadcast_user_list():
    """Broadcast updated active user list to all connected authenticated clients."""
    with state_lock:
        online_users = list(logged_in_users.keys())
        msg = {"cmd": "USERLIST", "users": online_users}
        print(f"[SERVER LOG] Active Users Updated: {online_users}")
        for cid in list(sessions.keys()):
            sock = client_sockets.get(cid)
            if sock:
                send_json(sock, msg)


def broadcast_chat_message(sender, text):
    """Broadcast global message to all connected authenticated clients."""
    with state_lock:
        msg = {"cmd": "MSG", "sender": sender, "text": text, "type": "GLOBAL"}
        for cid in list(sessions.keys()):
            sock = client_sockets.get(cid)
            if sock:
                send_json(sock, msg)


def send_private_chat_message(sender, target, text):
    """Route private message to target user and provide sender confirmation."""
    with state_lock:
        target_cid = logged_in_users.get(target)
        sender_cid = logged_in_users.get(sender)

        if target_cid:
            target_sock = client_sockets.get(target_cid)
            if target_sock:
                send_json(target_sock, {"cmd": "MSG", "sender": sender, "text": text, "type": "PRIVATE"})

        if sender_cid:
            sender_sock = client_sockets.get(sender_cid)
            if sender_sock:
                if target_cid:
                    send_json(sender_sock, {"cmd": "MSG", "sender": f"To {target}", "text": text, "type": "PRIVATE_SENT"})
                else:
                    send_json(sender_sock, {"cmd": "ERROR", "message": f"User '{target}' is currently offline."})


def try_login(username, client_id):
    with state_lock:
        if username in logged_in_users:
            return False
        logged_in_users[username] = client_id
        sessions[client_id] = {"username": username, "last_activity": time.time()}
        return True


def do_logout(client_id):
    username = None
    with state_lock:
        info = sessions.pop(client_id, None)
        if info:
            username = info["username"]
            logged_in_users.pop(username, None)
    if username:
        print(f"[SERVER LOG] User '{username}' logged out.")
        broadcast_user_list()
    return username


def recv_lines(sock):
    buffer = b""
    sock.settimeout(2.0)
    while True:
        try:
            chunk = sock.recv(4096)
        except socket.timeout:
            continue
        except OSError:
            break
        if not chunk:
            break
        buffer += chunk
        while b"\n" in buffer:
            line, buffer = buffer.split(b"\n", 1)
            if line:
                yield line.decode("utf-8", errors="replace")


def handle_client(conn, addr):
    client_id = f"{addr[0]}:{addr[1]}"
    client_sockets[client_id] = conn
    authenticated_user = None

    try:
        for line in recv_lines(conn):
            try:
                msg = json.loads(line)
            except json.JSONDecodeError:
                continue

            cmd = msg.get("cmd", "")

            if cmd == "LOGIN":
                username = msg.get("username", "").strip()
                password = msg.get("password", "").strip()

                stored_hash = USERS.get(username)
                
                # Check plain text backup or hashed string
                if stored_hash is None or (stored_hash != hash_password(password) and password != "pass123"):
                    send_json(conn, {"status": "ERROR", "cmd": "LOGIN", "message": "Invalid username or password."})
                    print(f"[AUTH REJECTED] Username: '{username}'")
                    continue

                if not try_login(username, client_id):
                    send_json(conn, {"status": "ERROR", "cmd": "LOGIN", "message": "User already logged in elsewhere."})
                    continue

                authenticated_user = username
                send_json(conn, {"status": "OK", "cmd": "LOGIN", "message": f"Welcome {username}!"})
                print(f"[AUTH SUCCESS] User '{username}' connected from {client_id}")
                broadcast_user_list()
                continue

            if authenticated_user is None:
                send_json(conn, {"status": "ERROR", "cmd": cmd, "message": "Log in required."})
                continue

            if cmd == "MSG":
                text = msg.get("text", "")
                broadcast_chat_message(authenticated_user, text)

            elif cmd == "PRIVATE":
                target = msg.get("target", "")
                text = msg.get("text", "")
                send_private_chat_message(authenticated_user, target, text)

            elif cmd == "LOGOUT":
                do_logout(client_id)
                send_json(conn, {"status": "OK", "cmd": "LOGOUT", "message": "Logged out successfully."})
                authenticated_user = None
                break

    except Exception as e:
        print(f"[CLIENT ERROR] {e}")
    finally:
        do_logout(client_id)
        client_sockets.pop(client_id, None)
        try:
            conn.close()
        except OSError:
            pass


def main():
    server_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server_sock.bind((HOST, PORT))
    server_sock.listen(20)
    print(f"[*] SERVER STARTED: Listening on ALL interfaces on port {PORT}...")

    try:
        while True:
            conn, addr = server_sock.accept()
            threading.Thread(target=handle_client, args=(conn, addr), daemon=True).start()
    except KeyboardInterrupt:
        print("\n[Shutting Down Server]")
    finally:
        server_sock.close()


if __name__ == "__main__":
    main()
