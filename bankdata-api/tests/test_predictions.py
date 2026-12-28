import pytest


def by_category(prediction):
    return {c["category"]: c for c in prediction["categories"]}


def test_forecast_for_the_latest_month(client, new_user, load_sample):
    h = new_user()
    load_sample(h)
    p = client.get("/predictions", headers=h).json()
    assert (p["month"], p["days_elapsed"], p["days_in_month"], p["confidence"]) == ("2026-12", 25, 31, "medium")
    c = by_category(p)
    assert "Income" not in c                                              # nothing spent in Income
    assert (c["Housing"]["projected"], c["Housing"]["basis"]) == (12500.0, "history")   # rent is not extrapolated
    assert (c["Groceries"]["projected"], c["Groceries"]["basis"]) == (250.0, "history")  # average of 200 and 300
    assert (c["Dining"]["projected"], c["Dining"]["basis"]) == (pytest.approx(112.84), "pace")  # 91 / 25 * 31, no history
    t = p["totals"]
    assert t["spent_so_far"] == 12841.0 and t["projected_spend"] == pytest.approx(12862.84)
    assert t["projected_income"] == 38000.0 and t["projected_net"] == pytest.approx(25137.16)
    assert t["projected_spend"] == pytest.approx(sum(x["projected"] for x in p["categories"]))
    n = p["next_month"]
    assert n["month"] == "2027-01" and n["projected_spend"] == pytest.approx(12787.61)
    assert n["projected_income"] == 38000.0 and n["projected_net"] == pytest.approx(25212.39)


def test_a_completed_month_uses_actual_spending(client, new_user, load_sample):
    h = new_user()
    load_sample(h)
    p = client.get("/predictions", params={"month": "2026-11"}, headers=h).json()
    assert (p["days_elapsed"], p["days_in_month"]) == (30, 30)
    assert all(c["basis"] == "actual" and c["projected"] == c["spent_so_far"] for c in p["categories"])


def test_a_future_month_is_forecast_from_history_only(client, new_user, load_sample):
    h = new_user()
    load_sample(h)
    p = client.get("/predictions", params={"month": "2027-01"}, headers=h).json()
    assert (p["days_elapsed"], p["confidence"], p["totals"]["spent_so_far"]) == (0, "high", 0.0)
    assert by_category(p)["Housing"]["projected"] == 12500.0 and p["next_month"]["month"] == "2027-02"


def test_running_hot_switches_to_pace(client, new_user, load_sample):
    h = new_user()
    load_sample(h)
    client.post("/transactions", headers=h, json={"date": "2026-12-20", "description": "party", "amount": -300, "category": "Groceries"})
    g = by_category(client.get("/predictions", headers=h).json())["Groceries"]
    assert g["spent_so_far"] == 550.0 and g["basis"] == "pace"
    assert g["projected"] == pytest.approx(550 / 25 * 31)               # 682.00


def test_budget_status(client, new_user, load_sample):
    h = new_user()
    load_sample(h)
    for cat, limit in (("Groceries", 200), ("Dining", 100), ("Housing", 20000)):
        client.put(f"/budgets/{cat}", headers=h, json={"monthly_limit": limit})
    c = by_category(client.get("/predictions", headers=h).json())
    assert c["Groceries"]["status"] == "over"          # already spent 250 of 200
    assert c["Dining"]["status"] == "at_risk"          # spent 91 but projected 112.84 > 100
    assert c["Housing"]["status"] == "ok"
    client.put("/budgets/Groceries", headers=h, json={"monthly_limit": 250})
    assert by_category(client.get("/predictions", headers=h).json())["Groceries"]["status"] == "ok"   # exactly on budget
    assert c["Dining"]["budget"] == 100.0


def test_no_data_means_no_forecast(client, new_user):
    h = new_user()
    assert client.get("/predictions", headers=h).status_code == 404
    assert client.get("/dashboard", headers=h).json() == {"has_data": False}


def test_dashboard_with_data(client, new_user, load_sample):
    h = new_user()
    load_sample(h)
    d = client.get("/dashboard", headers=h).json()
    assert (d["has_data"], d["account_count"], d["transaction_count"], d["balance"], d["month"]) == (True, 1, 11, 75659.0, "2026-12")
    assert len(d["recent_transactions"]) == 5 and d["recent_transactions"][0]["date"] == "2026-12-25"
    assert d["summary"] == client.get("/summary", headers=h).json()
    assert d["prediction"] == client.get("/predictions", headers=h).json()


def test_dashboard_and_predictions_are_private(client, new_user, load_sample):
    alice, bob = new_user("alice"), new_user("bob")
    load_sample(alice)
    assert client.get("/dashboard", headers=bob).json() == {"has_data": False}
    assert client.get("/predictions", headers=bob).status_code == 404


@pytest.mark.parametrize("month", ["2026-13", "abc"])
def test_predictions_reject_bad_months(client, new_user, load_sample, month):
    h = new_user()
    load_sample(h)
    assert client.get("/predictions", params={"month": month}, headers=h).status_code == 422
    
def test_dashboard_trend_has_six_months_oldest_first_and_zero_filled(client, new_user, load_sample):
    h = new_user()
    load_sample(h)
    t = client.get("/dashboard", headers=h).json()["trend"]
    assert [m["month"] for m in t] == ["2026-07", "2026-08", "2026-09", "2026-10", "2026-11", "2026-12"]
    assert [(m["income"], m["spent"]) for m in t] == [
        (0, 0), (0, 0), (0, 0), (38000.0, 12700.0), (38000.0, 12800.0), (38000.0, 12841.0)]


def test_dashboard_trend_ignores_other_users_and_later_months(client, new_user, load_sample):
    alice, bob = new_user("alice"), new_user("bob")
    load_sample(alice)
    client.post("/transactions", headers=bob, json={"date": "2026-12-05", "description": "x", "amount": -999})
    t = client.get("/dashboard", headers=alice).json()["trend"]
    assert t[-1]["spent"] == 12841.0