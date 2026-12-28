import pytest


def test_set_update_list_delete(client, new_user):
    h = new_user()
    assert client.put("/budgets/Groceries", headers=h, json={"monthly_limit": 900}).json() == {"category": "Groceries", "monthly_limit": 900.0}
    assert client.put("/budgets/Groceries", headers=h, json={"monthly_limit": 900}).status_code == 200    # same value twice is fine
    client.put("/budgets/Dining", headers=h, json={"monthly_limit": 500.5})
    client.put("/budgets/Groceries", headers=h, json={"monthly_limit": 100})                               # update, not duplicate
    assert client.get("/budgets", headers=h).json() == [{"category": "Dining", "monthly_limit": 500.5}, {"category": "Groceries", "monthly_limit": 100.0}]
    assert client.delete("/budgets/Dining", headers=h).status_code == 204
    assert client.delete("/budgets/Dining", headers=h).status_code == 204                                  # deleting twice is fine
    assert [b["category"] for b in client.get("/budgets", headers=h).json()] == ["Groceries"]


def test_category_names_with_spaces_and_slashes(client, new_user):
    h = new_user()
    assert client.put("/budgets/Eating Out", headers=h, json={"monthly_limit": 50}).status_code == 200
    assert client.put("/budgets/Food/Drink", headers=h, json={"monthly_limit": 5}).json()["category"] == "Food/Drink"
    assert {b["category"] for b in client.get("/budgets", headers=h).json()} == {"Eating Out", "Food/Drink"}
    assert client.delete("/budgets/Food/Drink", headers=h).status_code == 204


@pytest.mark.parametrize("body", [{"monthly_limit": -5}, {"monthly_limit": 12.345}, {"monthly_limit": "abc"}, {}])
def test_budget_validation(client, new_user, body):
    assert client.put("/budgets/X", headers=new_user(), json=body).status_code == 422


def test_budgets_are_private(client, new_user):
    alice, bob = new_user("alice"), new_user("bob")
    client.put("/budgets/Groceries", headers=alice, json={"monthly_limit": 900})
    assert client.get("/budgets", headers=bob).json() == []
    client.delete("/budgets/Groceries", headers=bob)
    assert len(client.get("/budgets", headers=alice).json()) == 1
    client.put("/budgets/Groceries", headers=bob, json={"monthly_limit": 1})
    assert client.get("/budgets", headers=alice).json()[0]["monthly_limit"] == 900.0


def test_summary_totals_for_a_month(client, new_user, load_sample):
    h = new_user()
    load_sample(h)
    s = client.get("/summary", headers=h).json()                       
    assert (s["month"], s["total_spent"], s["total_income"], s["net"]) == ("2026-12", 12841.0, 38000.0, 25159.0)
    by = {c["category"]: c for c in s["categories"]}
    assert (by["Housing"]["spent"], by["Groceries"]["spent"], by["Dining"]["spent"], by["Income"]["income"]) == (12500.0, 250.0, 91.0, 38000.0)
    nov = client.get("/summary", params={"month": "2026-11"}, headers=h).json()
    assert (nov["total_spent"], nov["total_income"]) == (12800.0, 38000.0)


def test_summary_budget_flags(client, new_user, load_sample):
    h = new_user()
    load_sample(h)
    client.put("/budgets/Groceries", headers=h, json={"monthly_limit": 200})     # spent 250
    client.put("/budgets/Dining", headers=h, json={"monthly_limit": 300})        # spent 91
    client.put("/budgets/Travel", headers=h, json={"monthly_limit": 500})        # nothing spent
    by = {c["category"]: c for c in client.get("/summary", headers=h).json()["categories"]}
    assert (by["Groceries"]["remaining"], by["Groceries"]["over_budget"]) == (-50.0, True)
    assert (by["Dining"]["remaining"], by["Dining"]["over_budget"]) == (209.0, False)
    assert (by["Travel"]["spent"], by["Travel"]["over_budget"]) == (0.0, False)         # budget-only category still listed
    assert by["Housing"]["budget"] is None and by["Housing"]["over_budget"] is False


def test_summary_boundaries_and_empty_months(client, new_user):
    h = new_user()
    for d in ("2026-11-30", "2026-12-01", "2026-12-31", "2027-01-01"):
        client.post("/transactions", headers=h, json={"date": d, "description": "x", "amount": -10})
    spent = lambda m: client.get("/summary", params={"month": m}, headers=h).json()["total_spent"]
    assert (spent("2026-11"), spent("2026-12"), spent("2027-01"), spent("2027-02")) == (10.0, 20.0, 10.0, 0.0)


@pytest.mark.parametrize("month", ["2026-13", "202612", "abc", "2026-00"])
def test_summary_rejects_bad_months(client, new_user, month):
    assert client.get("/summary", params={"month": month}, headers=new_user()).status_code == 422