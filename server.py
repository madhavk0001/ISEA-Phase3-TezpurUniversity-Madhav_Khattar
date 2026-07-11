import socket
import threading
import time
import csv
import os

HOST = "0.0.0.0"
PORT = 5000

clients = {}
lock = threading.Lock()

CHAT_HISTORY = "chat_history.csv"
PERFORMANCE_FILE = "performance_results.csv"

broadcast_count = 0
private_count = 0
messages_processed = 0
delivery_times = []
server_start = time.time()


def timestamp():
    return time.strftime("%Y-%m-%d %H:%M:%S")


# -----------------------------
# Create CSV if not present
# -----------------------------
if not os.path.exists(CHAT_HISTORY):
    with open(CHAT_HISTORY, "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow([
            "timestamp",
            "sender",
            "receiver",
            "message_type",
            "message"
        ])


# -----------------------------
# Save every message
# -----------------------------
def save_history(sender, receiver, msg_type, message):
    with open(CHAT_HISTORY, "a", newline="") as f:
        writer = csv.writer(f)
        writer.writerow([
            timestamp(),
            sender,
            receiver,
            msg_type,
            message
        ])


# -----------------------------
# Show previous messages
# -----------------------------
def send_previous_messages(conn, username):

    if not os.path.exists(CHAT_HISTORY):
        return

    rows = []

    with open(CHAT_HISTORY, "r") as f:

        reader = csv.DictReader(f)

        for row in reader:

            if row["sender"] == username:
                rows.append(row)

    if len(rows) == 0:
        return

    conn.send(
        "\n----- Last Five Messages -----\n".encode()
    )

    for row in rows[-5:]:

        conn.send(
            f'[{row["timestamp"]}] {row["message"]}\n'.encode()
        )

    conn.send("------------------------------\n".encode())


# -----------------------------
# Broadcast message
# -----------------------------
def broadcast(message, sender_socket=None):

    global broadcast_count
    global messages_processed

    start = time.time()

    with lock:

        for sock in list(clients.keys()):

            if sock != sender_socket:

                try:
                    sock.send(message.encode())

                except:
                    pass

    end = time.time()

    delivery_times.append((end - start) * 1000)

    broadcast_count += 1
    messages_processed += 1


# -----------------------------
# Private Message
# -----------------------------
def private_message(sender, receiver, message):

    global private_count
    global messages_processed

    with lock:

        for sock, info in clients.items():

            if info["username"] == receiver:

                try:

                    sock.send(
                        f"[PRIVATE] {sender}: {message}".encode()
                    )

                    private_count += 1
                    messages_processed += 1

                    save_history(
                        sender,
                        receiver,
                        "PRIVATE",
                        message
                    )

                    return True

                except:
                    return False

    return False


# -----------------------------
# Online users
# -----------------------------
def send_user_list(conn):

    with lock:

        users = []

        for info in clients.values():
            users.append(info["username"])

    conn.send(
        ("\nOnline Users:\n" +
         "\n".join(users) +
         "\n").encode()
    )


# -----------------------------
# Server statistics
# -----------------------------
def print_statistics():

    print("\n========== SERVER STATS ==========")

    print("Connected Users :", len(clients))
    print("Messages        :", messages_processed)
    print("Broadcast       :", broadcast_count)
    print("Private         :", private_count)

    print("==================================\n")
    
# -----------------------------
# Handle Client
# -----------------------------
def handle_client(conn, addr):

    try:

        conn.send("Enter Username: ".encode())

        username = conn.recv(1024).decode().strip()

        login_time = timestamp()

        with lock:

            clients[conn] = {
                "username": username,
                "ip": addr[0],
                "port": addr[1],
                "login_time": login_time,
                "status": "Online"
            }

        print(f"{username} connected from {addr[0]}:{addr[1]}")

        broadcast(f"\n*** {username} joined the chat ***")

        send_previous_messages(conn, username)

        print_statistics()

        while True:

            data = conn.recv(1024)

            if not data:
                break

            message = data.decode().strip()

            if message == "":
                continue

            # -------------------------
            # Private Message
            # -------------------------
            if message.startswith("/msg "):

                parts = message.split(" ", 2)

                if len(parts) < 3:

                    conn.send(
                        "Usage: /msg <username> <message>\n".encode()
                    )

                    continue

                receiver = parts[1]
                private_text = parts[2]

                success = private_message(
                    username,
                    receiver,
                    private_text
                )

                if success:

                    conn.send(
                        "[Server] Private message sent.\n".encode()
                    )

                else:

                    conn.send(
                        "[Server] User not found.\n".encode()
                    )

                continue

            # -------------------------
            # Online List
            # -------------------------
            if message == "/list":

                send_user_list(conn)

                continue

            # -------------------------
            # Normal Broadcast
            # -------------------------

            save_history(
                username,
                "ALL",
                "BROADCAST",
                message
            )

            print(f"[{username}] {message}")

            broadcast(
                f"[{username}] {message}",
                conn
            )

            print_statistics()

    except Exception as e:

        print("Client Error :", e)

    finally:

        with lock:

            if conn in clients:

                username = clients[conn]["username"]

                clients[conn]["status"] = "Offline"

                del clients[conn]

                broadcast(
                    f"\n*** {username} left the chat ***"
                )

        print_statistics()

        conn.close()
        
# -----------------------------
# Save Performance Results
# -----------------------------
def save_performance():

    elapsed = time.time() - server_start

    avg_delay = 0

    if delivery_times:
        avg_delay = sum(delivery_times) / len(delivery_times)

    throughput = 0

    if elapsed > 0:
        throughput = messages_processed / elapsed

    with open(PERFORMANCE_FILE, "w", newline="") as f:

        writer = csv.writer(f)

        writer.writerow([
            "clients",
            "broadcast_messages",
            "private_messages",
            "avg_delay_ms",
            "throughput_msgs_per_sec"
        ])

        writer.writerow([
            4,
            broadcast_count,
            private_count,
            round(avg_delay, 3),
            round(throughput, 3)
        ])

    print("\nPerformance results saved.")


# -----------------------------
# Main
# -----------------------------
def main():

    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)

    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)

    server.bind((HOST, PORT))

    server.listen(10)

    print("=" * 60)
    print(" Advanced Multi-Client TCP Chat Server ")
    print("=" * 60)
    print("Listening on Port", PORT)
    print()

    try:

        while True:

            conn, addr = server.accept()

            thread = threading.Thread(
                target=handle_client,
                args=(conn, addr),
                daemon=True
            )

            thread.start()

    except KeyboardInterrupt:

        print("\nServer shutting down...")

    finally:

        save_performance()

        server.close()


if __name__ == "__main__":
    main()
