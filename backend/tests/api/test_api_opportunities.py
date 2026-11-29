from datetime import datetime
from decimal import Decimal
from uuid import UUID, uuid4

import pytest


def titles(resp):
    return [i["title"] for i in resp.json()["items"]]


def test_list_shape_and_frontend_empty_params(make_client, seeded):
    client = make_client()
    r = client.get("/api/opportunities?bucket=&status=&q=&sort=")  # what api.ts sends
    assert r.status_code == 200
    body = r.json()
    assert set(body) == {"items", "total"}
    assert body["total"] == 3 == len(body["items"])


def test_filter_by_bucket_status_and_q(make_client, seeded):
    client = make_client()
    assert titles(client.get("/api/opportunities?bucket=strong")) == ["Alpha strong role"]
    assert titles(client.get("/api/opportunities?status=applied")) == ["Gamma low-fit gig"]
    assert titles(client.get("/api/opportunities?q=zebra")) == ["Zebra Labs FastAPI contractor"]
    assert client.get("/api/opportunities?q=zebra").json()["total"] == 1
    assert client.get("/api/opportunities?q=nothing-matches-this").json() == {"items": [], "total": 0}
    assert client.get("/api/opportunities?bucket=bogus").status_code == 422
    assert client.get("/api/opportunities?sort=bogus").status_code == 422


def test_sort_by_score_and_newest(make_client, seeded):
    client = make_client()
    expected_score = ["Alpha strong role", "Zebra Labs FastAPI contractor", "Gamma low-fit gig"]
    assert titles(client.get("/api/opportunities?sort=score")) == expected_score
    assert titles(client.get("/api/opportunities")) == expected_score
    assert titles(client.get("/api/opportunities?sort=newest")) == expected_score[::-1]


def test_get_by_id_unknown_and_malformed(make_client, seeded):
    client = make_client()
    r = client.get(f"/api/opportunities/{seeded['A'].id}")
    assert r.status_code == 200 and r.json()["id"] == str(seeded["A"].id)
    assert client.get(f"/api/opportunities/{uuid4()}").status_code == 404
    for bad in ("not-a-uuid", "123", "%20"):
        assert client.get(f"/api/opportunities/{bad}").status_code in (404, 422)


def test_patch_status_valid_and_invalid(make_client, seeded):
    client = make_client()
    oid = seeded["A"].id
    r = client.patch(f"/api/opportunities/{oid}/status", json={"status": "reviewing"})
    assert r.status_code == 200 and r.json()["status"] == "reviewing"
    assert client.get(f"/api/opportunities/{oid}").json()["status"] == "reviewing"
    assert titles(client.get("/api/opportunities?status=reviewing")) == ["Alpha strong role"]
    assert client.patch(f"/api/opportunities/{oid}/status", json={"status": "nope"}).status_code == 422
    assert client.patch(f"/api/opportunities/{oid}/status", json={}).status_code == 422
    assert client.patch(f"/api/opportunities/{uuid4()}/status", json={"status": "new"}).status_code == 404
    assert client.get(f"/api/opportunities/{oid}").json()["status"] == "reviewing"


def test_decimal_uuid_datetime_serialize_as_strings(make_client, seeded):
    client = make_client()
    data = client.get(f"/api/opportunities/{seeded['B'].id}").json()
    assert isinstance(data["budget_min"], str) and Decimal(data["budget_min"]) == Decimal("60.5")
    assert isinstance(data["budget_max"], str)
    assert isinstance(data["id"], str) and UUID(data["id"])
    for key in ("posted_at", "discovered_at", "created_at", "updated_at"):
        v = data[key]
        assert isinstance(v, str)
        assert datetime.fromisoformat(v).tzinfo is not None, f"{key} must carry a timezone: {v}"
    assert data["bucket"] == "possible" and data["status"] == "new"
    assert set(data["score"]) == {"skill_match", "work_type", "eligibility_clarity",
                                  "payment_clarity", "freshness", "seniority_fit", "application_route"}
