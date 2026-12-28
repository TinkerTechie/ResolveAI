"""Local operator-only account provisioning. Never pass a password on argv."""

import argparse
import base64
import getpass
import hashlib
import hmac
import os
import re
import secrets

import psycopg


def digest(password, salt):
    return hashlib.scrypt(
        password.encode(), salt=salt, n=2**17, r=8, p=1, maxmem=256 * 1024**2
    )


def encode(password):
    if not 15 <= len(password) <= 128:
        raise ValueError("Use 15 to 128 characters")
    salt = secrets.token_bytes(16)
    return base64.b64encode(salt + digest(password, salt)).decode()


def matches(password, encoded):
    data = base64.b64decode(encoded) if encoded else bytes(80)
    return hmac.compare_digest(digest(password, data[:16]), data[16:])


def manage():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["create", "disable", "reset"])
    parser.add_argument("username")
    parser.add_argument("--role", choices=["customer", "agent", "manager", "admin"])
    parser.add_argument("--buyer")
    a = parser.parse_args()
    desk = os.environ["CUSTOMER_ID"]
    if not re.fullmatch("[a-z][a-z0-9_.-]{2,47}", a.username) or a.username == "ops":
        parser.error("Use a unique lowercase login of 3-48 characters. ops is reserved")
    if a.action == "create" and (not a.role or (a.role == "customer") != bool(a.buyer)):
        parser.error("Specify --role. Only customers require --buyer")
    if a.action != "disable":
        pw = getpass.getpass("New password: ")
        if pw != getpass.getpass("Repeat password: "):
            parser.error("Passwords differ")
        hashed = encode(pw)
    with psycopg.connect(os.environ["DATABASE_URL"].replace("+asyncpg", "")) as c:
        if a.action == "create":
            if (
                a.buyer
                and a.buyer != desk
                and not c.execute(
                    "SELECT 1 FROM customers WHERE id=%s AND desk=%s", (a.buyer, desk)
                ).fetchone()
            ):
                parser.error("Unknown buyer for this desk")
            result = c.execute(
                "INSERT INTO accounts(username,desk,buyer,access_role,password_hash) VALUES(%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING",
                (a.username, desk, a.buyer, a.role, hashed),
            )
        elif a.action == "disable":
            result = c.execute(
                "UPDATE accounts SET enabled=false,version=version+1 WHERE username=%s AND desk=%s",
                (a.username, desk),
            )
        else:
            result = c.execute(
                "UPDATE accounts SET enabled=true,password_hash=%s,version=version+1 WHERE username=%s AND desk=%s",
                (hashed, a.username, desk),
            )
        if not result.rowcount:
            parser.error("Duplicate or unavailable account")
    print("Account updated")


if __name__ == "__main__":
    manage()
