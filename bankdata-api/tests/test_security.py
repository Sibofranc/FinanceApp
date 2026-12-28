import pytest

PROTECTED = [
     ("GET", "/me"), ("GET", "/accounts"), ("GET", "/transactions"), ("POST", "/transactions"),
    ("PUT", "/transactions/1"), ("DELETE", "/transactions/1"), ("GET", "/budgets"), ("PUT", "/budgets/X"),
    ("DELETE", "/budgets/X"), ("GET", "/summary"), ("GET", "/predictions"), ("GET", "/dashboard"),
    ("POST", "/import/preview"), ("POST", "/import/abc/commit"), ("DELETE", "/import/abc"),
]

@pytest.mark.parametrize("method,path", PROTECTED)
def test_every_user_endpoint_needs_a_valid_key(client, method, path):
    assert client.request(method, path).status_code == 401
    assert client.request(method, path, headers={"X-Api-Key": "not a real key"}).status_code == 401
    
def test_admin_endpoints_need_the_admin_key(client):
    assert client.post("/admin/users", json={"name": "x"}).status_code == 401
    assert client.post("/admin/users", json={"name": "x"}, headers={"X-Admin-Key": "wrong"}).status_code == 401
    assert client.post("/admin/users/1/rotate-key").status_code == 401
    
def test_a_user_key_is_not_an_admin_key(client, new_user):
    key = new_user()["X-Api-Key"]
    assert client.post("/admin/users", json={"name": "x"}, headers={"X-Admin-Key": key}).status_code == 401
    
def test_an_admin_key_is_not_a_user_key(client, admin_headers):
    assert client.get("/me", headers={"X-Api-Key": admin_headers["X-Admin-Key"]}).status_code == 401
    
def test_keys_are_stored_hashed(client, new_user, db_one):
    key = new_user()["X-Api-Key"]
    assert key.startswith("fk_")
    assert db_one("SELECT COUNT(*) FROM api_keys WHERE key_hash = ?", key) == 0
    assert len(db_one("SELECT key_hash FROM api_keys LIMIT 1")) == 64
    
def test_each_key_identifies_only_its_own_user(client, new_user):
    alice, bob = new_user("alice"), new_user("bob")
    assert client.get("/me", headers=alice).json()["name"] == "alice"
    assert client.get("/me", headers=bob).json()["name"] == "bob"
    
def test_rotating_a_key_kills_the_old_one(client, new_user, admin_headers):
    r = client.post("/admin/users", json={"name": "k"}, headers=admin_headers).json()
    old = {"X-Api-Key": r["api_key"]}
    new = client.post(f"/admin/users/{r['user_id']}/rotate-key", headers=admin_headers).json()["api_key"]
    assert client.get("/me", headers=old).status_code == 401
    assert client.get("/me", headers={"X-Api-Key": new}).status_code == 200
    
def test_rotating_an_unknown_user_is_404(client, admin_headers):
    assert client.post("/admin/users/9999/rotate-key", headers=admin_headers).status_code == 404
    
@pytest.mark.parametrize("body", [{}, {"name": ""}, {"name": "x" * 101}])
def test_user_creation_is_validated(client, admin_headers, body):
    assert client.post("/admin/users", json=body, headers=admin_headers).status_code == 422
    