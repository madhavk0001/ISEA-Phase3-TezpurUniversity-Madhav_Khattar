"""
create_users.py - One-time helper to create users.json with SHA-256 hashed
passwords. Run this BEFORE starting server.py.

Usage:
    python3 create_users.py
Then follow the prompts, or edit the USERS dict below and run directly.
"""

import hashlib
import json
import getpass

USERS_FILE = "users.json"


def hash_password(password: str) -> str:
    return hashlib.sha256(password.encode("utf-8")).hexdigest()


def main():
    users = {}

    # Option A: quick preset demo accounts (edit as you like)
    preset = {
        "alice": "Alice@123",
        "bob": "Bob@1234",
    }
    use_preset = input("Create preset demo accounts alice/bob? (y/n): ").strip().lower()
    if use_preset == "y":
        for uname, pwd in preset.items():
            users[uname] = hash_password(pwd)
            print(f"  Added user '{uname}' (password not stored in plaintext)")

    # Option B: interactively add more accounts
    while True:
        add_more = input("Add another user? (y/n): ").strip().lower()
        if add_more != "y":
            break
        uname = input("  Username: ").strip()
        pwd = getpass.getpass("  Password: ")
        if not uname or not pwd:
            print("  Username/password cannot be empty. Skipping.")
            continue
        users[uname] = hash_password(pwd)
        print(f"  Added user '{uname}'.")

    with open(USERS_FILE, "w") as f:
        json.dump(users, f, indent=2)

    print(f"\n{USERS_FILE} written with {len(users)} user(s).")
    print("Remember: only SHA-256 hashes are stored, never plaintext passwords.")


if __name__ == "__main__":
    main()
