from app.contracts import CONTRACT_VERSION
from app.evaluation.config import EvalConfig


def test_health_ok_and_never_leaks_secrets(make_client, secrets):
    client = make_client()
    r = client.get("/api/health")
    assert r.status_code == 200
    body = r.json()
    assert body == {"ok": True, "db_ok": True, "gemini_configured": True,
                    "contract_version": CONTRACT_VERSION}
    assert secrets["key"] not in r.text
    assert secrets["model"] not in r.text


def test_health_reports_missing_key(make_client):
    client = make_client(config=EvalConfig(api_key=None, model=None))
    assert client.get("/api/health").json()["gemini_configured"] is False


def test_cors_allows_localhost_3000_and_127(make_client):
    client = make_client()
    for origin in ("http://localhost:3000", "http://127.0.0.1:3000"):
        r = client.options("/api/opportunities/x/status", headers={
            "Origin": origin, "Access-Control-Request-Method": "PATCH",
            "Access-Control-Request-Headers": "content-type"})
        assert r.headers.get("access-control-allow-origin") == origin
        g = client.get("/api/health", headers={"Origin": origin})
        assert g.headers.get("access-control-allow-origin") == origin


def test_cors_rejects_other_origin(make_client):
    client = make_client()
    evil = "http://evil.example"
    pre = client.options("/api/opportunities", headers={
        "Origin": evil, "Access-Control-Request-Method": "GET"})
    assert "access-control-allow-origin" not in pre.headers
    g = client.get("/api/health", headers={"Origin": evil})
    assert "access-control-allow-origin" not in g.headers
