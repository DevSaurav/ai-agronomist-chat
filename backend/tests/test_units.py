from app.agent import classify_intent
from app.risk import is_high_risk
from app.websearch import is_allowed, is_public_http_url

ALLOWED = ["gov.au", "edu.au"]


def test_risk_rules():
    assert is_high_risk("Mix 2 L/ha of the product")
    assert is_high_risk("Which fungicide should I use?")
    assert not is_high_risk("Water in the morning and mulch the soil")


def test_allow_list_matches_host_suffix_only():
    assert is_allowed("https://www.agric.wa.gov.au/x", ALLOWED)
    assert is_allowed("https://uwa.edu.au/x", ALLOWED)
    assert not is_allowed("https://gov.au.evil.com/x", ALLOWED)
    assert not is_allowed("https://notgov.au/x", ALLOWED)


def test_ssrf_guard_blocks_local_and_non_http():
    assert not is_public_http_url("http://127.0.0.1:8000/admin")
    assert not is_public_http_url("http://localhost/")
    assert not is_public_http_url("http://169.254.169.254/latest/meta-data")
    assert not is_public_http_url("file:///etc/passwd")


def test_intent_classifier():
    assert classify_intent("whitefly on my plants") == "pest"
    assert classify_intent("how often should I water") == "irrigation"
    assert classify_intent("hello") == "other"
