from app.cursors import decode_cursor, encode_cursor
from app.security import hash_secret, new_token, verify_secret


def test_secret_hash_is_not_reversible_and_verifies() -> None:
    encoded = hash_secret("secret")
    assert encoded != "secret"
    assert verify_secret("secret", encoded)
    assert not verify_secret("wrong", encoded)


def test_token_has_prefix_and_entropy() -> None:
    raw, prefix, encoded = new_token()
    assert raw.startswith("rlk_")
    assert prefix == raw[:10]
    assert verify_secret(raw, encoded)


def test_cursor_signature_rejects_tampering() -> None:
    cursor = encode_cursor(
        "2026-08-26T00:00:00+00:00|00000000-0000-0000-0000-000000000001", "secret"
    )
    assert decode_cursor(cursor, "secret").endswith("000000000001")
    try:
        decode_cursor(cursor + "x", "secret")
    except ValueError:
        pass
    else:
        raise AssertionError("tampered cursor was accepted")
