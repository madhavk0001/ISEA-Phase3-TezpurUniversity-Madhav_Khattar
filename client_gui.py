import socket
import threading
import tkinter as tk
from tkinter import messagebox
from tkinter.scrolledtext import ScrolledText

PORT = 5000

client = None
connected = False

root = tk.Tk()
root.title("TCP Chat Client")
root.geometry("700x500")

login_frame = tk.Frame(root)
chat_frame = tk.Frame(root)

username_var = tk.StringVar()
server_ip_var = tk.StringVar(value="10.0.0.1")

status_var = tk.StringVar()
status_var.set("Disconnected")

message_area = None
entry_message = None
users_list = None

def append_message(msg):
    message_area.config(state="normal")
    message_area.insert(tk.END, msg + "\n")
    message_area.see(tk.END)
    message_area.config(state="disabled")


def receive_messages():
    global connected

    while connected:
        try:
            msg = client.recv(1024).decode()

            if not msg:
                break

            if "Online Users:" in msg:
                users_list.delete(0, tk.END)

                lines = msg.split("\n")

                start = False

                for line in lines:

                    if line.strip() == "Online Users:":
                        start = True
                        continue

                    if start and line.strip():
                        users_list.insert(tk.END, line.strip())

            else:
                append_message(msg)

        except:
            break

    connected = False
    status_var.set("Disconnected")
    
def connect_server():
    global client
    global connected

    username = username_var.get().strip()
    server_ip = server_ip_var.get().strip()

    if username == "":
        messagebox.showerror("Error", "Username cannot be empty")
        return

    try:

        client = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        client.connect((server_ip, PORT))

        prompt = client.recv(1024).decode()

        client.send(username.encode())

        connected = True

        status_var.set("Connected")

        login_frame.pack_forget()
        chat_frame.pack(fill="both", expand=True)

        threading.Thread(
            target=receive_messages,
            daemon=True
        ).start()

    except Exception as e:
        messagebox.showerror("Connection Error", str(e))
        
tk.Label(
    login_frame,
    text="GUI Chat Login",
    font=("Arial",16)
).pack(pady=15)

tk.Label(login_frame,text="Server IP").pack()

tk.Entry(
    login_frame,
    textvariable=server_ip_var,
    width=30
).pack()

tk.Label(login_frame,text="Username").pack()

tk.Entry(
    login_frame,
    textvariable=username_var,
    width=30
).pack(pady=10)

tk.Button(
    login_frame,
    text="Connect",
    command=connect_server,
    width=20
).pack()

login_frame.pack(fill="both", expand=True)

# -----------------------------
# Send Message
# -----------------------------
def send_message(event=None):

    global connected

    if not connected:
        return

    message = entry_message.get().strip()

    if message == "":
        return

    try:
        client.send(message.encode())
        entry_message.delete(0, tk.END)

    except:
        messagebox.showerror("Error", "Unable to send message.")
        
# -----------------------------
# Disconnect
# -----------------------------
def disconnect():

    global connected

    connected = False

    try:
        client.close()
    except:
        pass

    root.destroy()
    
# -----------------------------
# Chat Layout
# -----------------------------

left_frame = tk.Frame(chat_frame)
left_frame.pack(side="left", fill="both", expand=True)

right_frame = tk.Frame(chat_frame)
right_frame.pack(side="right", fill="y")

message_area = ScrolledText(
    left_frame,
    state="disabled",
    width=70,
    height=22
)

message_area.pack(padx=10, pady=10)

entry_message = tk.Entry(
    left_frame,
    width=60
)

entry_message.pack(
    side="left",
    padx=10,
    pady=5
)

entry_message.bind("<Return>", send_message)

send_button = tk.Button(
    left_frame,
    text="Send",
    command=send_message,
    width=10
)

send_button.pack(side="left", padx=5)

disconnect_button = tk.Button(
    right_frame,
    text="Disconnect",
    command=disconnect,
    width=18
)

disconnect_button.pack(pady=10)

tk.Label(
    right_frame,
    text="Online Users"
).pack()

users_list = tk.Listbox(
    right_frame,
    width=20,
    height=18
)

users_list.pack(padx=5, pady=5)

status_label = tk.Label(
    right_frame,
    textvariable=status_var,
    fg="green"
)

status_label.pack(pady=10)

root.protocol(
    "WM_DELETE_WINDOW",
    disconnect
)

root.mainloop()
    

