"""
client_gui.py - Secure TCP Client with Tkinter GUI
Assignment 7: Secure Network Application Development Using TCP

Networking logic is kept independent from the GUI logic (Development Guideline).
"""

import socket
import json
import threading
import queue
import tkinter as tk
from tkinter import messagebox, scrolledtext

SERVER_HOST = "10.0.0.1"   # change to server's Mininet IP, e.g. "10.0.0.1"
SERVER_PORT = 5000


# ---------------------------------------------------------------------------
# Networking layer (independent of GUI)
# ---------------------------------------------------------------------------
class SecureTCPClient:
    def __init__(self, host, port, on_message):
        self.host = host
        self.port = port
        self.sock = None
        self.on_message = on_message   # callback(dict) invoked for every server message
        self._recv_thread = None
        self._running = False

    def connect(self):
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.sock.connect((self.host, self.port))
        self._running = True
        self._recv_thread = threading.Thread(target=self._receive_loop, daemon=True)
        self._recv_thread.start()

    def _receive_loop(self):
        buffer = b""
        try:
            while self._running:
                chunk = self.sock.recv(4096)
                if not chunk:
                    break
                buffer += chunk
                while b"\n" in buffer:
                    line, buffer = buffer.split(b"\n", 1)
                    if line:
                        try:
                            msg = json.loads(line.decode("utf-8"))
                        except json.JSONDecodeError:
                            continue
                        self.on_message(msg)
        except OSError:
            pass

    def send(self, obj: dict):
        if not self.sock:
            return
        data = (json.dumps(obj) + "\n").encode("utf-8")
        try:
            self.sock.sendall(data)
        except OSError:
            pass

    def login(self, username, password):
        self.send({"cmd": "LOGIN", "username": username, "password": password})

    def send_message(self, text):
        self.send({"cmd": "MSG", "text": text})

    def logout(self):
        self.send({"cmd": "LOGOUT"})

    def close(self):
        self._running = False
        if self.sock:
            try:
                self.sock.close()
            except OSError:
                pass


# ---------------------------------------------------------------------------
# GUI layer
# ---------------------------------------------------------------------------
class ClientGUI:
    def __init__(self, root):
        self.root = root
        self.root.title("Secure TCP Client")
        self.root.geometry("420x420")
        self.msg_queue = queue.Queue()
        self.client = SecureTCPClient(SERVER_HOST, SERVER_PORT, self._enqueue_message)
        self.username = None

        self._build_login_frame()
        self.root.after(100, self._poll_queue)

    # -- message plumbing: network thread -> queue -> Tk main thread -------
    def _enqueue_message(self, msg):
        self.msg_queue.put(msg)

    def _poll_queue(self):
        try:
            while True:
                msg = self.msg_queue.get_nowait()
                self._handle_server_message(msg)
        except queue.Empty:
            pass
        self.root.after(100, self._poll_queue)

    def _handle_server_message(self, msg):
        cmd = msg.get("cmd")
        status = msg.get("status")
        text = msg.get("message", "")

        if cmd == "LOGIN":
            if status == "OK":
                self.username = self.username_entry.get().strip()
                self._build_chat_frame()
            else:
                messagebox.showerror("Login Failed", text)

        elif cmd == "MSG":
            if hasattr(self, "chat_box"):
                self.chat_box.configure(state="normal")
                self.chat_box.insert(tk.END, f"[server] {text}\n")
                self.chat_box.configure(state="disabled")
                self.chat_box.see(tk.END)

        elif cmd == "LOGOUT":
            if status == "TIMEOUT":
                messagebox.showwarning("Session Timeout", text)
            self._build_login_frame()

    # -- Login screen -------------------------------------------------------
    def _clear_root(self):
        for widget in self.root.winfo_children():
            widget.destroy()

    def _build_login_frame(self):
        self._clear_root()
        frame = tk.Frame(self.root, padx=20, pady=20)
        frame.pack(expand=True)

        tk.Label(frame, text="Secure Login", font=("Arial", 16, "bold")).grid(
            row=0, column=0, columnspan=2, pady=(0, 15))

        tk.Label(frame, text="Username:").grid(row=1, column=0, sticky="e", pady=5)
        self.username_entry = tk.Entry(frame, width=25)
        self.username_entry.grid(row=1, column=1, pady=5)

        tk.Label(frame, text="Password:").grid(row=2, column=0, sticky="e", pady=5)
        self.password_entry = tk.Entry(frame, width=25, show="*")
        self.password_entry.grid(row=2, column=1, pady=5)

        tk.Button(frame, text="Login", width=15, command=self._on_login_click).grid(
            row=3, column=0, columnspan=2, pady=15)

        self.status_label = tk.Label(frame, text="", fg="red")
        self.status_label.grid(row=4, column=0, columnspan=2)

        if not self.client._running:
            try:
                self.client.connect()
            except OSError as e:
                self.status_label.config(text=f"Cannot reach server: {e}")

    def _on_login_click(self):
        username = self.username_entry.get().strip()
        password = self.password_entry.get()
        if not username or not password:
            self.status_label.config(text="Username and password required.")
            return
        self.client.login(username, password)

    # -- Chat / authenticated screen ----------------------------------------
    def _build_chat_frame(self):
        self._clear_root()
        frame = tk.Frame(self.root, padx=10, pady=10)
        frame.pack(expand=True, fill="both")

        tk.Label(frame, text=f"Logged in as: {self.username}",
                 font=("Arial", 12, "bold")).pack(anchor="w")

        self.chat_box = scrolledtext.ScrolledText(frame, state="disabled", height=15)
        self.chat_box.pack(fill="both", expand=True, pady=10)

        bottom = tk.Frame(frame)
        bottom.pack(fill="x")

        self.msg_entry = tk.Entry(bottom)
        self.msg_entry.pack(side="left", fill="x", expand=True, padx=(0, 5))
        self.msg_entry.bind("<Return>", lambda e: self._on_send_click())

        tk.Button(bottom, text="Send", command=self._on_send_click).pack(side="left")
        tk.Button(bottom, text="Logout", fg="red",
                  command=self._on_logout_click).pack(side="left", padx=(5, 0))

    def _on_send_click(self):
        text = self.msg_entry.get().strip()
        if text:
            self.client.send_message(text)
            self.msg_entry.delete(0, tk.END)

    def _on_logout_click(self):
        self.client.logout()


def main():
    root = tk.Tk()
    app = ClientGUI(root)

    def on_close():
        app.client.close()
        root.destroy()

    root.protocol("WM_DELETE_WINDOW", on_close)
    root.mainloop()


if __name__ == "__main__":
    main()
