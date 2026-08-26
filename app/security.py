import base64
import hashlib
import hmac
import secrets

ITERATIONS = 310_000


def hash_secret(secret: str, salt: bytes | None = None) -> str:
    salt = salt or secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", secret.encode(), salt, ITERATIONS)
    return f"pbkdf2_sha256${ITERATIONS}${base64.urlsafe_b64encode(salt).decode()}${digest.hex()}"


def verify_secret(secret: str, encoded: str) -> bool:
    try:
        algorithm, iterations, salt_text, expected = encoded.split("$")
        actual = hashlib.pbkdf2_hmac(
            "sha256", secret.encode(), base64.urlsafe_b64decode(salt_text), int(iterations)
        ).hex()
        return algorithm == "pbkdf2_sha256" and hmac.compare_digest(actual, expected)
    except (ValueError, TypeError):
        return False


def new_token() -> tuple[str, str, str]:
    raw = "rlk_" + secrets.token_urlsafe(32)
    return raw, raw[:10], hash_secret(raw)
