import pytest

from services.api.app.passwords import hash_password, verify_password


def test_password_round_trip_and_wrong_password():
    encoded = hash_password("example-password-123")
    assert verify_password("example-password-123", encoded)
    assert not verify_password("different-password-123", encoded)


def test_identical_passwords_use_different_salts():
    first = hash_password("example-password-123")
    second = hash_password("example-password-123")
    assert first != second


@pytest.mark.parametrize("password", ["short", "x" * 129])
def test_invalid_password_length(password):
    with pytest.raises(ValueError):
        hash_password(password)


@pytest.mark.parametrize("encoded", [
    "",
    "invalid",
    "pbkdf2_sha256$600000$invalid$invalid",
    "pbkdf2_sha256$999999999$00$00",
])
def test_malformed_hash_fails_closed(encoded):
    assert not verify_password("example-password-123", encoded)
