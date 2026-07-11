# ISEA-Phase3-TezpurUniversity-Madhav_Khattar

# GUI-Based Multi-Client Chat Application Using TCP

## Objective

Develop a GUI-based multi-client TCP chat application by extending the previous terminal-based implementation using Python Tkinter.

---

## Software Requirements

* Ubuntu
* Python 3
* Mininet
* Wireshark
* Tkinter

---

## Network Topology

Server : h1

Clients : h2, h3, h4, h5

Topology Command:

```bash
sudo mn --topo single,5
```

---

## Execution Steps

### Start Server

```bash
python3 server.py
```

### Start Client

```bash
python3 client_gui.py
```

Enter the server IP and username, then click **Connect**.

---

## Features

* GUI Login
* Broadcast Messaging
* Private Messaging
* Online Users List
* Join/Leave Notifications
* Disconnect Button
* Background Message Receiving
* Multi-client Support

---

## Project Structure

```
server.py
client_gui.py
screenshots/
report.pdf
README.md
```

---

## Sample Screenshots

* Login Window
* Successful Connection
* Broadcast Messaging
* Private Messaging
* Online Users List
* User Join
* User Leave
* Wireshark Verification

---

## Implementation

The application reuses the Assignment 5 TCP networking logic while replacing the terminal client with a Tkinter-based graphical interface. A background thread is used to receive incoming messages so that the GUI remains responsive during communication.
