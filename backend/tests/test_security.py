from app.core.security import hash_password, verify_password, hash_token

def test_password_hashing_uses_non_plaintext_and_verifies():
    encoded = hash_password("StrongPass-2026!")
    assert encoded != "StrongPass-2026!"
    assert verify_password("StrongPass-2026!", encoded)
    assert not verify_password("wrong", encoded)

def test_refresh_token_hash_is_one_way_deterministic():
    assert hash_token("secret") == hash_token("secret")
    assert hash_token("secret") != "secret"
