import io, os

os.environ["DB_NAME"] = "bankdata_test"
os.environ["ADMIN_KEY"] = "test-admin-key"
assert os.environ["DB_NAME"].endswith("_test"), "Tests must never run against a real database"

from datetime import date
import pytest, xlwt
from fastapi.testclient import TestClient
from app.db import connect
from app.main import app

TABLES = ["import_staging", "budgets", "transactions", "accounts", "api_keys", "users"]

ROWS = [
    ("2026-10-01", "Rent", -12500.00, "Housing"),
    ("2026-10-10", "Groceries shop", -200.00, "Groceries"),
    ("2026-10-25", "Salary", 38000.00, "Income"),
    ("2026-11-01", "Rent", -12500.00, "Housing"),
    ("2026-11-10", "Groceries shop", -300.00, "Groceries"),
    ("2026-11-25", "Salary", 38000.00, "Income"),
    ("2026-12-01", "Rent", -12500.00, "Housing"),
    ("2026-12-10", "Groceries shop", -250.00, "Groceries"),
    ("2026-12-10", "Coffee", -45.50, "Dining"),
    ("2026-12-10", "Coffee", -45.50, "Dining"),
    ("2026-12-25", "Salary", 38000.00, "Income"),
]

def build_csv() -> bytes:
    lines = ["Date,Description,Amount,Category"] + [f"{d},{n},{a:.2f},{c}" for d,n,a,c in ROWS]
    return ("\n".join(lines) + "\n").encode()

def build_xml() -> bytes:
    items = "".join(f"<transaction><date>{d}</date><description>{n}</description>"
                    f"<amount>{a:.2f}</amount><category>{c}</category></transaction>" for d,n,a,c in ROWS)
    return f'<?xml version="1.0" encoding="UTF-8"?><transactions>{items}</transactions>'.encode()

def build_xls() -> bytes:
    wb = xlwt.Workbook()
    ws = wb.add_sheet("Transactions")
    datefmt = xlwt.easyxf(num_format_str="YYYY-MM-DD")
    for c, h in enumerate(["Date", "Description", "Debit", "Credit", "Category"]):
        ws.write(0, c, h)
    for r, (d,n,a,c) in enumerate(ROWS, start=1):
        ws.write(r, 0, date.fromisoformat(d), datefmt)
        ws.write(r, 1, n)
        ws.write(r, 2 if a < 0 else 3, abs(a))
        ws.write(r, 4, c)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()

@pytest.fixture
def client():
    with TestClient(app) as c:
        conn = connect()
        conn.execute("SET FOREIGN_KEY_CHECKS = 0")
        for t in TABLES:
            conn.execute(f"TRUNCATE TABLE {t}")
        conn.execute("SET FOREIGN_KEY_CHECKS = 1")
        conn.commit()
        conn.close()
        yield c

@pytest.fixture
def admin_headers():
    return {"X-Admin-Key": "test-admin-key"}

@pytest.fixture
def db_one():
    def run(sql, *params):
        conn = connect()
        try:
            return list(conn.execute(sql, params).fetchone().values())[0]
        finally:
            conn.close()
    return run

@pytest.fixture
def new_user(client, admin_headers):
    def make(name="alice"):
        r = client.post("/admin/users", json={"name":name}, headers=admin_headers)
        assert r.status_code == 201, r.text
        return {"X-Api-Key": r.json()["api_key"]}
    return make

@pytest.fixture
def sample_files():
    return {"csv": ("sample.csv", build_csv()), "xml": ("sample.xml", build_xml()), "xls": ("sample.xls", build_xls())}

@pytest.fixture
def preview(client):
    def run(hearders, name, data, account="Checking"):
        return client.post("/import/preview", files = {"file": (name, data)}, data={"account": account}, headers=hearders)
    return run

@pytest.fixture
def load_sample(client, preview, sample_files):
    def run(headers, fmt="csv"):
        name, data = sample_files[fmt]
        token = preview(headers, name, data).json()["token"]
        r = client.post(f"/import/{token}/commit", headers=headers)
        assert r.status_code == 200, r.text
        return r.json()
    return run
