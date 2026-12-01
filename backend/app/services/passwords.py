"""Password hashing (bcrypt). Replaces the earlier demo behaviour that stored passwords as received."""
import hmac
import bcrypt

MIN_LENGTH, MAX_BYTES = 6, 72  # bcrypt only uses the first 72 bytes


def check_policy(password: str):
    if len(password) < MIN_LENGTH:
        return f"Password must be at least {MIN_LENGTH} characters."
    if len(password.encode()) > MAX_BYTES:
        return f"Password is too long (max {MAX_BYTES} bytes)."
    return None


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def is_hashed(stored: str) -> bool:
    return stored.startswith("$2")


def verify_password(password: str, stored: str) -> bool:
    if is_hashed(stored):
        try:
            return bcrypt.checkpw(password.encode(), stored.encode())
        except ValueError:
            return False
    return hmac.compare_digest(password, stored)  # legacy plaintext row; upgraded at next login
