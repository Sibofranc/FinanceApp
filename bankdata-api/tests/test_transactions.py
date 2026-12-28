import pytest


def test_list_is_newest_first_and_complete(client, new_user, load_sample):
    h = new_user()
    load_sample(h)
    r = client.get("/transactions", headers=h).json()
    assert r["count"] == 11
    dates = [t["date"] for t in r["items"]]
    assert dates == sorted(dates, reverse=True)
    assert (r["items"][0]["date"], r["items"][0]["description"], r["items"][0]["amount"]) == ("2026-12-25", "Salary", 38000.0)
    assert set(r["items"][0]) == {"id", "date", "description", "amount", "category", "account", "source"}


def test_field_selection(client, new_user, load_sample):
    h = new_user()
    load_sample(h)
    items = client.get("/transactions", params={"fields": "date,amount", "limit": 3}, headers=h).json()["items"]
    assert len(items) == 3 and all(set(i) == {"date", "amount"} for i in items)
    assert client.get("/transactions", params={"fields": "user_id"}, headers=h).status_code == 400
    assert client.get("/transactions", params={"fields": "date,password"}, headers=h).status_code == 400


@pytest.mark.parametrize("params,expected", [
    ({"category": "Groceries"}, 3), ({"category": "Nope"}, 0),
    ({"from": "2026-12-01"}, 5), ({"to": "2026-10-31"}, 3),
    ({"from": "2026-11-01", "to": "2026-11-30"}, 3), ({"category": "Groceries", "from": "2026-11-01"}, 2),
    ({"account": "Checking"}, 11), ({"account": "Nope"}, 0),
])
def test_filters(client, new_user, load_sample, params, expected):
    h = new_user()
    load_sample(h)
    assert client.get("/transactions", params=params, headers=h).json()["count"] == expected


def test_paging(client, new_user, load_sample):
    h = new_user()
    load_sample(h)
    pages = [client.get("/transactions", params={"limit": 5, "offset": o}, headers=h).json()["items"] for o in (0, 5, 10)]
    assert [len(p) for p in pages] == [5, 5, 1]
    ids = [t["id"] for p in pages for t in p]
    assert len(set(ids)) == 11


@pytest.mark.parametrize("params", [{"from": "nonsense"}, {"limit": 0}, {"limit": 5000}, {"offset": -1}])
def test_bad_query_parameters_are_422(client, new_user, params):
    assert client.get("/transactions", params=params, headers=new_user()).status_code == 422


def test_accounts_show_count_and_balance(client, new_user, load_sample):
    h = new_user()
    load_sample(h)
    assert client.get("/accounts", headers=h).json() == [{"name": "Checking", "transactions": 11, "balance": 75659.0}]


def test_users_never_see_each_others_data(client, new_user, load_sample):
    alice, bob = new_user("alice"), new_user("bob")
    load_sample(alice)
    assert client.get("/transactions", headers=bob).json() == {"count": 0, "items": []}
    assert client.get("/accounts", headers=bob).json() == []
    assert client.get("/summary", headers=bob).json()["total_spent"] == 0


def test_manual_entry_roundtrip(client, new_user, db_one):
    h = new_user()
    r = client.post("/transactions", headers=h, json={"date": "2026-12-03", "description": "  Lunch  ", "amount": -150.5, "category": "Dining"})
    t = r.json()
    assert r.status_code == 201
    assert (t["description"], t["amount"], t["category"], t["account"], t["source"]) == ("Lunch", -150.5, "Dining", "Manual", "manual")
    assert db_one("SELECT amount_cents FROM transactions WHERE id = ?", t["id"]) == -15050
    e = client.put(f"/transactions/{t['id']}", headers=h, json={"date": "2026-12-04", "description": "Dinner", "amount": -300, "category": "Dining", "account": "Cash"})
    assert (e.json()["description"], e.json()["amount"], e.json()["account"]) == ("Dinner", -300.0, "Cash")
    assert client.delete(f"/transactions/{t['id']}", headers=h).status_code == 204
    assert client.delete(f"/transactions/{t['id']}", headers=h).status_code == 404


def test_identical_manual_entries_are_allowed(client, new_user, db_one):
    h = new_user()
    entry = {"date": "2026-12-03", "description": "Coffee", "amount": -4.5}
    assert client.post("/transactions", headers=h, json=entry).status_code == 201
    assert client.post("/transactions", headers=h, json=entry).status_code == 201
    assert db_one("SELECT COUNT(*) FROM transactions") == 2


def test_imported_transactions_are_read_only(client, new_user, load_sample):
    h = new_user()
    load_sample(h)
    tid = client.get("/transactions", headers=h).json()["items"][0]["id"]
    assert client.delete(f"/transactions/{tid}", headers=h).status_code == 403
    assert client.put(f"/transactions/{tid}", headers=h, json={"date": "2026-12-04", "description": "x", "amount": 1}).status_code == 403


def test_other_users_cannot_edit_or_delete_my_transactions(client, new_user):
    alice, bob = new_user("alice"), new_user("bob")
    tid = client.post("/transactions", headers=alice, json={"date": "2026-12-03", "description": "mine", "amount": -5}).json()["id"]
    assert client.delete(f"/transactions/{tid}", headers=bob).status_code == 404
    assert client.put(f"/transactions/{tid}", headers=bob, json={"date": "2026-12-03", "description": "hacked", "amount": 1}).status_code == 404
    assert client.get("/transactions", headers=alice).json()["items"][0]["description"] == "mine"


@pytest.mark.parametrize("payload", [
    {"date": "2026-12-03", "description": "x", "amount": 12.345},      # too many decimals
    {"date": "2026-12-03", "description": "x", "amount": 0},           # zero
    {"date": "2026-12-03", "description": "x", "amount": "abc"},
    {"date": "2026-12-03", "amount": 5},                               # no description
    {"date": "2026-12-03", "description": "   ", "amount": 5},         # blank description
    {"date": "bad", "description": "x", "amount": 5},
    {"description": "x", "amount": 5},                                 # no date
])
def test_manual_entry_validation(client, new_user, payload):
    assert client.post("/transactions", headers=new_user(), json=payload).status_code == 422