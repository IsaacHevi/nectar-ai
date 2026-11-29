import re

from app.normalization.hashing import make_content_hash


def test_spacing_and_case_insensitive():
    a = "Acme | Backend Engineer | REMOTE\n\nWe build things."
    b = "  acme |   BACKEND engineer | remote \n We   build   things.  "
    assert make_content_hash(a) == make_content_hash(b)


def test_different_text_different_hash():
    assert make_content_hash("Acme hiring a backend dev") != make_content_hash("Acme hiring a frontend dev")


def test_is_sha256_hex():
    assert re.fullmatch(r"[0-9a-f]{64}", make_content_hash("hello"))


def test_known_value():
    # sha256("hello world")
    assert make_content_hash("  Hello   WORLD ") == (
        "b94d27b9934d3e08a52e52d7da7dabfac484efe37a5380ee9088f7ace2efcde9"
    )
