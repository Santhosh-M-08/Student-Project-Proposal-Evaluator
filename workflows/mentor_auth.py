"""Single mentor account for the local or access-restricted demo."""
from dataclasses import dataclass
from getpass import getpass
import hashlib
import hmac
import json
from pathlib import Path
import secrets
from tempfile import NamedTemporaryFile
from threading import Lock
from time import monotonic

from config import BASE_DIR

ACCOUNT_FILE = BASE_DIR / "database" / "mentor_account.json"
ITERATIONS = 600_000
SESSION_SECONDS = 4 * 60 * 60


@dataclass(frozen=True)
class MentorAccount:
    username: str
    salt: bytes
    digest: bytes

    @property
    def version(self):
        return hashlib.sha256(self.username.encode() + self.salt + self.digest).hexdigest()


def _digest(password, salt):
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt, ITERATIONS)


def load_account(path=None):
    path = ACCOUNT_FILE if path is None else path
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
        username = record["username"]
        salt, digest = bytes.fromhex(record["salt"]), bytes.fromhex(record["digest"])
        if not valid_username(username) or len(salt) != 16 or len(digest) != 32:
            return None
        return MentorAccount(username, salt, digest)
    except (OSError, ValueError, TypeError, KeyError):
        return None


def valid_username(username):
    return (
        isinstance(username, str)
        and 1 <= len(username) <= 64
        and username == username.strip()
        and username.isprintable()
    )


def save_account(username, password, path=None):
    path = ACCOUNT_FILE if path is None else path
    if not valid_username(username):
        raise ValueError("Choose a mentor username of 1–64 printable characters.")
    if len(password) < 12 or len(password.encode()) > 512:
        raise ValueError("Choose a password of at least 12 characters, at most 512 bytes.")
    salt = secrets.token_bytes(16)
    data = {"username": username, "salt": salt.hex(), "digest": _digest(password, salt).hex()}
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as file:
        tmp = Path(file.name)
        json.dump(data, file)
    try:
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


def check_password(account, username, password):
    if account is None or len(password.encode()) > 512 or len(username) > 64:
        return False
    correct_digest = hmac.compare_digest(account.digest, _digest(password, account.salt))
    correct_user = hmac.compare_digest(account.username.encode(), username.strip().encode())
    return correct_digest and correct_user


class LoginThrottle:
    """Share a short cooldown across sessions in this dashboard process."""
    def __init__(self):
        self.lock = Lock()
        self.version = None
        self.failures = 0
        self.blocked_until = 0.0

    def attempt(self, account, username, password):
        with self.lock:
            if account.version != self.version:
                self.version = account.version
                self.failures = 0
                self.blocked_until = 0.0
            now = monotonic()
            if now < self.blocked_until:
                return "wait"
            if check_password(account, username, password):
                self.failures = 0
                return "ok"
            self.failures += 1
            if self.failures >= 5:
                self.blocked_until = now + 30
                self.failures = 0
            return "invalid"


def main():
    if ACCOUNT_FILE.exists() and input("Replace the existing mentor account? [y/N] ").strip().lower() != "y":
        return
    username = input("Mentor username (used in the decision history): ").strip()
    password = getpass("New mentor password (at least 12 characters): ")
    if password != getpass("Repeat password: "):
        raise SystemExit("Passwords did not match. Account was not changed.")
    try:
        save_account(username, password)
    except ValueError as error:
        raise SystemExit(str(error)) from error
    print("Mentor account saved. Open Mentor Login in the dashboard.")


if __name__ == "__main__":
    main()
