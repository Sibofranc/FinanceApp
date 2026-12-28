import pytest


def link(client, admin_headers, ref="app-user-42", **extra):
    return client.post("/admin/users/link", json={"external_ref": ref, "name": "Alice", **extra}, headers=admin_headers)


def test_a_returning_login_gets_the_same_data_back(client, admin_headers, load_sample):
    first = link(client, admin_headers).json()
    assert first["created"] is True
    load_sample({"X-Api-Key": first["api_key"]})
    second = link(client, admin_headers, create=False).json()           # the user logs in again later
    assert second["user_id"] == first["user_id"] and second["created"] is False
    assert second["api_key"] != first["api_key"]                         # a fresh key for this login
    d = client.get("/dashboard", headers={"X-Api-Key": second["api_key"]}).json()
    assert d["has_data"] and d["transaction_count"] == 11


def test_looking_up_an_unknown_user_does_not_create_one(client, admin_headers, db_one):
    assert link(client, admin_headers, create=False).status_code == 404
    assert db_one("SELECT COUNT(*) FROM users") == 0


def test_different_app_users_get_different_data_spaces(client, admin_headers, load_sample):
    a = link(client, admin_headers, "user-a").json()
    b = link(client, admin_headers, "user-b").json()
    assert a["user_id"] != b["user_id"]
    load_sample({"X-Api-Key": a["api_key"]})
    assert client.get("/dashboard", headers={"X-Api-Key": b["api_key"]}).json() == {"has_data": False}


def test_linking_needs_the_admin_key(client, new_user):
    body = {"external_ref": "x", "name": "x"}
    assert client.post("/admin/users/link", json=body).status_code == 401
    assert client.post("/admin/users/link", json=body, headers={"X-Admin-Key": new_user()["X-Api-Key"]}).status_code == 401


def test_only_the_newest_keys_stay_active(client, admin_headers):
    keys = [link(client, admin_headers).json()["api_key"] for _ in range(7)]
    status = [client.get("/me", headers={"X-Api-Key": k}).status_code for k in keys]
    assert status == [401, 401, 200, 200, 200, 200, 200]


def test_linking_does_not_disturb_other_users_keys(client, admin_headers, new_user):
    other = new_user("other")
    for _ in range(7):
        link(client, admin_headers)
    assert client.get("/me", headers=other).status_code == 200


@pytest.mark.parametrize("body", [{}, {"external_ref": ""}, {"external_ref": "x" * 129}, {"external_ref": "x", "name": ""}])
def test_link_validation(client, admin_headers, body):
    assert client.post("/admin/users/link", json=body, headers=admin_headers).status_code == 422


def test_a_ref_survives_odd_characters(client, admin_headers):
    ref = "auth0|abc-123 ü/é"
    assert link(client, admin_headers, ref).json()["created"] is True
    assert link(client, admin_headers, ref).json()["created"] is False