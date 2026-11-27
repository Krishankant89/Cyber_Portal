import pytest
from cryptography.fernet import Fernet


def test_encrypt_decrypt_roundtrip():
    from app.core.encryption import decrypt, encrypt

    original = "919876543210"
    encrypted = encrypt(original)
    assert encrypted != original
    assert encrypted.startswith("gAAAAA")
    assert decrypt(encrypted) == original


def test_encrypt_produces_different_output_each_time():
    from app.core.encryption import encrypt

    value = "919876543210"
    assert encrypt(value) != encrypt(value)


def test_decrypt_raises_on_corrupted_ciphertext():
    from app.core.encryption import decrypt

    with pytest.raises(ValueError, match="decryption failed"):
        decrypt("gAAAAAnot_a_real_fernet_token_corrupted_data_here")


def test_decrypt_raises_on_wrong_key(monkeypatch):
    from app.core import encryption

    encrypted = encryption.encrypt("919876543210")
    different_key = Fernet.generate_key()
    monkeypatch.setattr(
        "app.core.encryption._load_fernet",
        lambda: Fernet(different_key),
    )
    with pytest.raises(ValueError):
        encryption.decrypt(encrypted)


def test_decrypt_or_legacy_handles_plaintext():
    from app.core.encryption import decrypt_or_legacy

    assert decrypt_or_legacy("919876543210") == "919876543210"


def test_decrypt_or_legacy_handles_encrypted():
    from app.core.encryption import decrypt_or_legacy, encrypt

    value = "919876543210"
    assert decrypt_or_legacy(encrypt(value)) == value


def test_empty_string_passthrough():
    from app.core.encryption import decrypt, encrypt

    assert encrypt("") == ""
    assert decrypt("") == ""
