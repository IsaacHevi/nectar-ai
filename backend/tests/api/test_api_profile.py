import pytest

from app.contracts import default_profile


def test_get_default_profile(make_client):
    client = make_client()
    r = client.get("/api/profile")
    assert r.status_code == 200
    d = default_profile()
    assert r.json()["skills"] == d.skills
    assert r.json()["strong_threshold"] == 80 and r.json()["possible_threshold"] == 60


def test_put_valid_bumps_version_by_one_and_persists(make_client):
    client = make_client()
    got = client.get("/api/profile").json()
    got["skills"] = ["Python", "Rust"]
    got["min_budget"] = "1500.00"
    r = client.put("/api/profile", json=got)
    assert r.status_code == 200
    saved = r.json()
    assert saved["version"] == got["version"] + 1
    assert saved["skills"] == ["Python", "Rust"]
    assert isinstance(saved["min_budget"], str)  # Decimal -> string
    again = client.put("/api/profile", json=saved).json()
    assert again["version"] == saved["version"] + 1
    assert client.get("/api/profile").json()["version"] == again["version"]


@pytest.mark.parametrize("change", [
    {"strong_threshold": 101},
    {"possible_threshold": -1},
    {"strong_threshold": 60, "possible_threshold": 60},
    {"strong_threshold": 50, "possible_threshold": 70},
    {"freshness_hours": 0},
    {"portfolio_url": "ftp://example.com"},
    {"portfolio_url": "example.com"},
])
def test_put_invalid_profile_is_422(make_client, change):
    client = make_client()
    body = {**client.get("/api/profile").json(), **change}
    assert client.put("/api/profile", json=body).status_code == 422
    assert client.get("/api/profile").json()["version"] == 1  # nothing saved
