#!/usr/bin/env python3
"""
client_gui.py - GUI Client with Full Support for Broadcast, Private Messages, 
Dynamic User List Sync, and Multi-Window Demonstration.
"""

import socket
import json
import threading
import queue
import tkinter as tk
from tkinter import ttk, messagebox, scrolledtext

def load_config():
    with open("config.json", "r") as f:
        return json.load(f)

CONFIG = load_config()
SERVER_HOST = CONFIG["SERVER_HOST"]
SERVER_PORT = CONFIG["SERVER_PORT"]

class SecureTCPClient:
    def __init__(self, host, port, on_message):
        self.host = host
        self.port = port
        self.sock = None
        self.on_message = on_message
        self._running = False

    def connect(self):
        try:
            self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.sock.connect((self.host, self.port))
            self._running = True
            threading.Thread(target=self._receive_loop, daemon=True).start()
            return True
        except OSError as e:
            return False

    def _receive_loop(self):
        buffer = b""
        while self._running:
            try:
                chunk = self.sock.recv(4096)
                if not chunk:
                    break
                buffer += chunk
                while b"\n" in buffer:
                    line, buffer = buffer.split(b"\n", 1)
                    if line:
                        msg = json.loads(line.decode("utf-8"))
                        self.on_message(msg)
            except Exception:
                break
        self._running = False

    def send(self, obj: dict):
        if not self.sock or not self._running:
            return
        try:
            data = (json.dumps(obj) + "\n").encode("utf-8")
            self.sock.sendall(data)
        except OSError:
            self._running = False

    def close(self):
        self._running = False
        if self.sock:
            try:
                self.sock.close()
            except OSError:
                pass

class ClientGUI:
    def __init__(self, root):
        self.root = root
        self.root.title("ISEA Networking Application Client")
        self.root.geometry("600x450")
        self.msg_queue = queue.Queue()
        self.client = SecureTCPClient(SERVER_HOST, SERVER_PORT, self._enqueue_message)
        self.username = None

        self._build_login_frame()
        self.root.after(100, self._poll_queue)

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

        elif cmd == "USERLIST":
            users = msg.get("users", [])
            self._update_user_list(users)

        elif cmd == "MSG":
            msg_type = msg.get("type", "GLOBAL")
            sender = msg.get("sender", "Server")
            body = msg.get("text", "")
            
            if hasattr(self, "chat_box"):
                self.chat_box.configure(state="normal")
                if msg_type == "GLOBAL":
                    self.chat_box.insert(tk.END, f"[GLOBAL] {sender}: {body}\n")
                elif msg_type == "PRIVATE":
                    self.chat_box.insert(tk.END, f"[PRIVATE from {sender}]: {body}\n")
                elif msg_type == "PRIVATE_SENT":
                    self.chat_box.insert(tk.END, f"[{sender}]: {body}\n")
                self.chat_box.configure(state="disabled")
                self.chat_box.see(tk.END)

        elif cmd == "ERROR":
            messagebox.showerror("Error", text)

    def _build_login_frame(self):
        for widget in self.root.winfo_children():
            widget.destroy()

        frame = ttk.LabelFrame(self.root, text=" Authentication ")
        frame.place(relx=0.5, rely=0.5, anchor=tk.CENTER, width=320, height=200)

        ttk.Label(frame, text="Username:").grid(row=0, column=0, padx=10, pady=10, sticky="e")
        self.username_entry = ttk.Entry(frame)
        self.username_entry.grid(row=0, column=1, padx=10, pady=10)
        self.username_entry.insert(0, "alice")

        ttk.Label(frame, text="Password:").grid(row=1, column=0, padx=10, pady=10, sticky="e")
        self.password_entry = ttk.Entry(frame, show="*")
        self.password_entry.grid(row=1, column=1, padx=10, pady=10)
        self.password_entry.insert(0, "pass123")

        ttk.Button(frame, text="Login", command=self._on_login_click).grid(row=2, column=0, columnspan=2, pady=10)

    def _on_login_click(self):
        username = self.username_entry.get().strip()
        password = self.password_entry.get().strip()
        if not username or not password:
            messagebox.showerror("Error", "Username and password required.")
            return

        if not self.client.sock:
            if not self.client.connect():
                messagebox.showerror("Connection Error", "Cannot connect to server.")
                return

        self.client.send({"cmd": "LOGIN", "username": username, "password": password})

    def _build_chat_frame(self):
        for widget in self.root.winfo_children():
            widget.destroy()

        top_frame = ttk.Frame(self.root)
        top_frame.pack(fill=tk.X, padx=10, pady=5)
        ttk.Label(top_frame, text=f"Logged in as: {self.username}", font=("Arial", 10, "bold")).pack(side=tk.LEFT)
        ttk.Button(top_frame, text="Logout", command=self._on_logout_click).pack(side=tk.RIGHT)

        main_frame = ttk.Frame(self.root)
        main_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=5)

        self.chat_box = scrolledtext.ScrolledText(main_frame, state="disabled", wrap=tk.WORD)
        self.chat_box.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0, 5))

        right_pane = ttk.Frame(main_frame, width=150)
        right_pane.pack(side=tk.RIGHT, fill=tk.Y)

        ttk.Label(right_pane, text="Online Users").pack(anchor="w")
        self.user_listbox = tk.Listbox(right_pane)
        self.user_listbox.pack(fill=tk.BOTH, expand=True)

        input_frame = ttk.Frame(self.root)
        input_frame.pack(fill=tk.X, padx=10, pady=10)

        self.msg_entry = ttk.Entry(input_frame)
        self.msg_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 5))
        self.msg_entry.bind("<Return>", lambda e: self._on_send_broadcast())

        ttk.Button(input_frame, text="Broadcast", command=self._on_send_broadcast).pack(side=tk.LEFT, padx=2)
        ttk.Button(input_frame, text="Send Private", command=self._on_send_private).pack(side=tk.LEFT, padx=2)

    def _update_user_list(self, users):
        if hasattr(self, "user_listbox"):
            self.user_listbox.delete(0, tk.END)
            for u in users:
                if u != self.username:
                    self.user_listbox.insert(tk.END, u)

    def _on_send_broadcast(self):
        text = self.msg_entry.get().strip()
        if text:
            self.client.send({"cmd": "MSG", "text": text})
            self.msg_entry.delete(0, tk.END)

    def _on_send_private(self):
        selected = self.user_listbox.curselection()
        if not selected:
            messagebox.showwarning("Select Target", "Select a user from Online Users list.")
            return

        target_user = self.user_listbox.get(selected[0])
        text = self.msg_entry.get().strip()
        if text:
            self.client.send({"cmd": "PRIVATE", "target": target_user, "text": text})
            self.msg_entry.delete(0, tk.END)

    def _on_logout_click(self):
        self.client.send({"cmd": "LOGOUT"})
        self.client.close()
        self._build_login_frame()

def main():
    root = tk.Tk()
    app = ClientGUI(root)

    def on_close():
        if app.client:
            app.client.send({"cmd": "LOGOUT"})
            app.client.close()
        root.destroy()

    root.protocol("WM_DELETE_WINDOW", on_close)
    root.mainloop()

if __name__ == "__main__":
    main()
