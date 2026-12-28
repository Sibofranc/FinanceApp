from contextlib import asynccontextmanager
from fastapi import Depends, FastAPI, HTTPException, File, Form, UploadFile, Query
from pydantic import BaseModel, Field, ConfigDict
from .db import get_conn, init_db
from .security import current_user, hash_key, new_key, require_admin
from .parsers import parse_file
from datetime import date as Date
from decimal import Decimal
from collections import defaultdict
import hashlib, json, secrets, pymysql, calendar

MAX_UPLOAD = 5 * 1024 * 1024
DUPLICATE_KEY = 1062
MAX_ACTIVE_KEYS = 5

@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield

app = FastAPI(title="Bank Data API", lifespan=lifespan)

#---------------------------------------Checking the DB connection status-------------------------------------------
@app.get("/health")
def health(conn=Depends(get_conn)):
    conn.execute("SELECT 1")
    return {"status": "ok", "database": "connected"}

class UserIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)

#---------------------------------------------Connecting as the admin and adding a user-----------------------------------------   
@app.post("/admin/users", status_code=201)
def create_user(body: UserIn, _=Depends(require_admin), conn=Depends(get_conn)):
    user_id = conn.execute("INSERT INTO users(name) VALUES(?)", (body.name,)).lastrowid
    key = new_key()
    conn.execute("INSERT INTO api_keys(user_id, key_hash) VALUES (?, ?)", (user_id, hash_key(key)))
    conn.commit()
    return {"user_id": user_id, "api_key": key, "note": "Store this key now; it cannot be shown again."}

#-------------------------------------------Generating a new user apikey------------------------------------------------------
@app.post("/admin/users/{user_id}/rotate-key")
def rotate_key(user_id: int, _=Depends(require_admin), conn=Depends(get_conn)):
    if not conn.execute("SELECT 1 AS found FROM users WHERE id = ?", (user_id,)).fetchone():
        raise HTTPException(404, "No such user")
    
    conn.execute("UPDATE api_keys SET revoked = 1 WHERE user_id = ?", (user_id,))
    key = new_key()
    conn.execute("INSERT INTO api_keys(user_id, key_hash) VALUES (?, ?)", (user_id, hash_key(key)))
    conn.commit()
    return {"user_id": user_id, "api_key": key}

class LinkIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    external_ref: str = Field(min_length=1, max_length=128, description="the user's id in YOUR app")
    name: str = Field("User", min_length=1, max_length=100)
    create: bool = Field(True, description="false = only look the user up (404 if they have no data yet)")
    
@app.post("/admin/users/link")
def link_user(body: LinkIn, _=Depends(require_admin), conn=Depends(get_conn)):
    row = conn.execute("SELECT id FROM users WHERE external_ref = ?", (body.external_ref,)).fetchone()
    created = False
    if row:
        user_id = row["id"]
    elif body.create:
        try:
            user_id = conn.execute("INSERT INTO users(name, external_ref) VALUES (?, ?)",
                                   (body.name, body.external_ref)).lastrowid
            created = True
        except pymysql.err.IntegrityError as e:
            if e.args[0] != DUPLICATE_KEY:
                raise
            user_id = conn.execute("SELECT id FROM users WHERE external_ref = ?",
                                   (body.external_ref,)).fetchone()["id"]
    else:
        raise HTTPException(404, "No data for this user yet")
    
    key = new_key()
    conn.execute("INSERT INTO api_keys(user_id, key_hash) VALUES (?, ?)", (user_id, hash_key(key)))
    conn.execute(
        "UPDATE api_keys SET revoked = 1 WHERE user_id = ? AND revoked = 0 AND id NOT IN "
        "(SELECT id FROM (SELECT id FROM api_keys WHERE user_id = ? AND revoked = 0 " 
        "ORDER BY id DESC LIMIT ?) AS newest)", (user_id, user_id, MAX_ACTIVE_KEYS)
    )
    conn.commit()
    return {"user_id": user_id, "api_key":key, "created": created}
    
#------------------------------------------------Checking if the user exists-------------------------------------------------
@app.get("/me")
def me(user_id: int = Depends(current_user), conn = Depends(get_conn)):
    return conn.execute("SELECT id, name, created_at FROM users WHERE id = ?", (user_id,)).fetchone()

async def _read_upload(file: UploadFile):
    """Reading the uploaded files and parse it."""
    data = await file.read(MAX_UPLOAD + 1)
    if len(data) > MAX_UPLOAD:
        raise HTTPException(413, "File too large (5 MB) max...")
    try:
        return parse_file(file.filename or "", data)
    except ValueError as e:
        raise HTTPException(400, str(e))
    except Exception:
        raise HTTPException(400, "Could not read file; is it a valid export?")
    
def _fingerprints(records: list[dict], default_account: str) -> list[tuple[str, str]]:
    """A single (account, fingerprint) per record. Fingerprinting a transaction, so uploading the same file 
    twice is detected. A counter keeps genuine same day repeats"""
    seen: dict[str, int] = {}
    out = []
    for rec in records:
        acct = rec["account"] or default_account
        base = f"{rec['date']}|{rec['description']}|{rec['amount_cents']}|{acct}"
        n = seen[base] = seen.get(base, 0) + 1
        out.append((acct, hashlib.sha256(f"{base}|{n}".encode()).hexdigest()))
        
    return out
    
def get_account_id(conn, user_id: int, name: str) -> int:
    """Getting the user's account by name"""
    conn.execute("INSERT IGNORE INTO accounts(user_id, name) VALUES (?,?)", (user_id, name))
    return conn.execute(
        "SELECT id FROM accounts WHERE user_id = ? AND name = ?", (user_id, name)
    ).fetchone()["id"]
    
def _insert_records(conn, user_id: int, fmt: str, records: list[dict], default_account: str):
    """Insertion of rows; rows that are already stored and have the same fingerprint get skipped."""
    imported = duplicates = 0
    for rec, (acct, fp) in zip(records, _fingerprints(records, default_account)):
        try:
            conn.execute(
                "INSERT INTO transactions"
                "(user_id, account_id, date, description, amount_cents, category, source, fingerprint)"
                " VALUES (?,?,?,?,?,?,?,?)",
                (user_id, get_account_id(conn, user_id, acct), rec["date"], rec["description"],
                 rec["amount_cents"], rec["category"], fmt, fp)
            )
            imported += 1
        except pymysql.err.IntegrityError as e:
            if e.args[0] != DUPLICATE_KEY:
                raise
            duplicates +=1
    return imported, duplicates

#------------------------------------------------------Preview---------------------------------------------
@app.post("/import/preview")
async def import_preview(file: UploadFile = File(...), account: str = Form("Imported"),
                         user_id: int = Depends(current_user), conn = Depends(get_conn)):
    """Parse and validate only. Nothing is saved yet."""
    fmt, records, errors = await _read_upload(file)
    
    conn.execute("DELETE FROM import_staging WHERE created_at < NOW() - INTERVAL 1 HOUR")
    
    already_saved = 0
    for _acct, fp in _fingerprints(records, account):
        if conn.execute("SELECT 1 AS found FROM transactions WHERE user_id = ? AND fingerprint = ?",
                        (user_id, fp)).fetchone():
            already_saved += 1
            
    token = secrets.token_urlsafe(16)
    conn.execute(
        "INSERT INTO import_staging (token, user_id, filename, fmt, account, rows_json) "
        "VALUES (?,?,?,?,?,?)",
        (token, user_id, file.filename, fmt, account, json.dumps(records, default=str())),
    )
    conn.commit()
    
    return {
        "token": token,
        "format": fmt,
        "total_rows": len(records),
        "new_rows": len(records) - already_saved,
        "duplicate_rows": already_saved,
        "total_income": sum(r["amount_cents"] for r in records if r["amount_cents"] > 0) / 100,
        "total_expenses": -sum(r["amount_cents"] for r in records if r["amount_cents"] < 0) /100,
        "sample": [{"date": r["date"], "description": r["description"], "amount": r["amount_cents"] /100,
                    "category": r["category"], "account": r["account"] or account} for r in records[:10]],
        "errors": errors[:20],
        "error_count": len(errors),
        
    }    

#-------------------------------------------------------Saving of the previewed files--------------------------------    
@app.post("/import/{token}/commit")
def import_commit(token: str, user_id: int = Depends(current_user), conn=Depends(get_conn)):
    """Clicking save"""
    row = conn.execute("SELECT * FROM import_staging WHERE token = ? AND user_id = ?",
                       (token, user_id)).fetchone()
    if not row:
        raise HTTPException(404, "Preview not found or expired; upload the file again")
    imported, duplicates = _insert_records(conn, user_id, row["fmt"], json.loads(row["rows_json"]), row["account"])
    conn.execute("DELETE FROM import_staging WHERE token = ?", (token,))
    conn.commit()
    return {"format": row["fmt"], "imported": imported, "duplicates_skipped": duplicates}

@app.delete("/import/{token}", status_code=204)
def import_discard(token: str, user_id: int = Depends(current_user), conn=Depends(get_conn)):
    conn.execute("DELETE FROM import_staging WHERE token = ? AND user_id = ?", (token, user_id))
    conn.commit()
    

#----------------------------Reading accounts and transactions ------------------------------

ALLOWED_FIELDS = ["id", "date", "description", "amount", "category", "account", "source"]
TX_SELECT = ("SELECT t.id, t.date, t.description, t.amount_cents, t.category, t.source, a.name AS account "
             "FROM transactions t JOIN accounts a ON a.id = t.account_id")

def tx_dict(r) -> dict:
    """Shaping the API returns"""
    return {"id" : r["id"], "date": r["date"].isoformat(), "description": r["description"],
            "amount": r["amount_cents"] / 100, "category": r["category"], "account": r["account"],
            "source": r["source"]}
    
@app.get("/accounts")
def list_accounts(user_id: int = Depends(current_user), conn = Depends(get_conn)):
    rows = conn.execute(
        "SELECT a.name, COUNT(t.id) AS transactions, COALESCE(SUM(t.amount_cents), 0) AS balance_cents "
        "FROM accounts a LEFT JOIN transactions t ON t.account_id = a.id "
        "WHERE a.user_id = ? GROUP BY a.id, a.name ORDER BY a.name", (user_id,)
    ).fetchall()
    
    return [{"name": r["name"], "transactions": r["transactions"], "balance": r["balance_cents"] / 100}
            for r in rows]
    
@app.get("/transactions")
def list_transactions(
    from_ : Date | None = Query(None, alias="from"),
    to: Date | None = None,
    category: str | None = None,
    account: str | None = None,
    fields: str | None = Query(None, description="comma list, e.g. date, amount, category"),
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    user_id: int = Depends(current_user),
    conn = Depends(get_conn),    
):
    wanted = ALLOWED_FIELDS
    if fields:
        wanted = [f.strip() for f in fields.split(",") if f.strip()]
        bad = [f for f in wanted if f not in ALLOWED_FIELDS]
        if bad:
            raise HTTPException(400, f"Unknown field(s): {bad}. Allowed: {ALLOWED_FIELDS}")
        
    sql = TX_SELECT + " WHERE t.user_id = ?"
    params: list = [user_id]
    if from_:
        sql += " AND t.date >= ?"
        params.append(from_)
    if to:
        sql += " AND t.date <= ?"
        params.append(to)
    if category:
        sql += " AND t.category = ?"
        params.append(category)
    if account:
        sql += " AND a.name = ?"
        params.append(account)
    
    sql += " ORDER BY t.date DESC, t.id DESC LIMIT ? OFFSET ?"
    rows = conn.execute(sql, params + [limit, offset]).fetchall()
    return {"count": len(rows), "items": [{k: v for k, v in tx_dict(r).items() if k in wanted}
            for r in rows]}
    
    
#---------------------------------------------- Manual entry ---------------------------------------------------
    
class TxIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    date: Date
    description: str = Field(min_length=1, max_length=255)
    amount: Decimal = Field(max_digits=12, decimal_places=2, description="negative = expense, positive = income")
    category: str = Field("Uncategorized", min_length=1, max_length=64)
    account: str = Field("Manual", min_length=1, max_length=64)
    
def _cents(body: TxIn) -> int:
    if body.amount==0:
        raise HTTPException(422, "Amount can't be 0")
    return int(body.amount * 100)

def _get_tx(conn, user_id: int, tx_id: int):
    row = conn.execute(TX_SELECT + " WHERE t.id = ? AND t.user_id = ?", (tx_id, user_id)).fetchone()
    if not row:
        raise HTTPException(404, "Transaction not found")
    return row

@app.post("/transactions", status_code = 201)
def add_transaction(body: TxIn, user_id: int = Depends(current_user), conn=Depends(get_conn)):
    tx_id = conn.execute(
        "INSERT INTO transactions(user_id, account_id, date, description, amount_cents, category, source)"
        "VALUES (?,?,?,?,?,?, 'manual')",
        (user_id, get_account_id(conn, user_id, body.account), body.date, body.description, _cents(body), body.category)
    ).lastrowid
    conn.commit()
    return tx_dict(_get_tx(conn, user_id, tx_id))

@app.put("/transactions/{tx_id}")
def edit_transaction(tx_id: int, body: TxIn, user_id: int = Depends(current_user), conn=Depends(get_conn)):
    if _get_tx(conn, user_id, tx_id)["source"] != "manual":
        raise HTTPException(403, "Imported transactions are read-only; only manual ones can be edited")
    conn.execute(
        "UPDATE transactions SET account_id = ?, date = ?, description = ?, amount_cents = ?, category = ?"
        "WHERE id = ? AND user_id = ?",
        (get_account_id(conn, user_id, body.account), body.date, body.description, _cents(body), body.category, tx_id, user_id))
    conn.commit()
    return tx_dict(_get_tx(conn, user_id, tx_id))

@app.delete("/transactions/{tx_id}", status_code=204)
def delete_transaction(tx_id: int, user_id: int = Depends(current_user), conn=Depends(get_conn)):
    if _get_tx(conn, user_id, tx_id)["source"] != "manual":
        raise HTTPException(403, "Imported transactions are read-only; only manual ones can be deleted")
    conn.execute("DELETE FROM transactions WHERE id = ? AND user_id = ?", (tx_id, user_id))
    conn.commit()

#------------------------------------------Budgets-------------------------------------
class BudgetIn(BaseModel):
    monthly_limit: Decimal = Field(ge=0, max_digits=12, decimal_places=2)
    
@app.put("/budgets/{category:path}")
def set_budget(category: str, body: BudgetIn, user_id: int = Depends(current_user), conn=Depends(get_conn)):
    """Set or update the user's monthly limit for a category."""
    category = category.strip()
    if not category or len(category) > 64:
        raise HTTPException(422, "Category must be 1-64 charactes")
    cents = int(body.monthly_limit * 100)
    conn.execute(
        "INSERT INTO budgets(user_id, category, monthly_limit_cents) VALUES (?,?,?) "
        "ON DUPLICATE KEY UPDATE monthly_limit_cents = ?",
        (user_id, category, cents, cents)
    )
    conn.commit()
    return {"category": category, "monthly_limit": cents / 100}

@app.get("/budgets")
def list_budgets(user_id: int = Depends(current_user), conn=Depends(get_conn)):
    rows = conn.execute("SELECT category, monthly_limit_cents FROM budgets WHERE user_id = ? ORDER BY category ",
                        (user_id,)).fetchall()
    return [{"category": r["category"], "monthly_limit": r["monthly_limit_cents"] / 100} for r in rows]

@app.delete("/budgets/{category:path}", status_code=204)
def delete_budgets(category: str, user_id: int = Depends(current_user), conn = Depends(get_conn)):
        conn.execute("DELETE FROM budgets WHERE user_id = ? AND category = ?", (user_id, category.strip()))
        conn.commit()
        
#--------------------------------------Monthly summary: spent vs budget------------------------------------

def _latest_date(conn, user_id: int) -> Date | None:
    return conn.execute("SELECT MAX(date) AS d FROM transactions WHERE user_id = ?", (user_id,)).fetchone()["d"]

@app.get("/summary")
def summary(month: str | None = Query(None, pattern=r"^\d{4}-(0[1-9]|1[0-2])$",
                                      description="YYYY-MM; default = latest month that has data"),
            user_id: int = Depends(current_user), conn=Depends(get_conn)):
    if month is None:
        latest = _latest_date(conn, user_id) or Date.today()
        month = latest.strftime("%Y-%m")
    year, mon = int(month[:4]), int(month[5:7])
    start = Date(year, mon, 1)
    end = Date(year + (mon == 12), mon % 12 + 1, 1)
    
    spent = {r["category"]: r for r in conn.execute(
        "SELECT category, "
        "COALESCE(SUM(CASE WHEN amount_cents < 0 THEN -amount_cents ELSE 0 END), 0) AS spent, "
        "COALESCE(SUM(CASE WHEN amount_cents > 0 THEN amount_cents ELSE 0 END), 0) AS income "
        "FROM transactions WHERE user_id = ? AND date >= ? AND date < ? GROUP BY category",
        (user_id, start, end)
    ).fetchall()}
    limits = {r["category"]: r["monthly_limit_cents"] for r in conn.execute(
        "SELECT category, monthly_limit_cents FROM budgets WHERE user_id = ?",
        (user_id,)
    ).fetchall()}
    
    categories, total_spent, total_income = [], 0, 0
    for cat in sorted(set(spent) | set(limits)):
        s = spent[cat]["spent"] if cat in spent else 0
        inc = spent[cat]["income"] if cat in spent else 0
        limit = limits.get(cat)
        total_spent += s
        total_income += inc
        categories.append({
            "category": cat, "spent": s / 100, "income": inc / 100,
            "budget": None if limit is None else limit / 100,
            "remaining": None if limit is None else (limit - s) / 100,
            "over_budget": limit is not None and s > limit,
        })
    return {"month": month, "total_spent": total_spent / 100, "total_income": total_income / 100,
            "net": (total_income - total_spent) / 100, "categories": categories}
    
#---------------------------------Predictions--------------------------------------------

def _month_add(month: str, delta: int) -> str:
    """'2026-12 + 1 -> '2027-01"""
    idx = int(month[:4]) * 12 + int(month[5:7]) - 1 + delta
    return f"{idx // 12:04d}-{idx % 12 + 1:02d}"

def build_predictions(conn, user_id: int, month: str | None = None) -> dict | None:
    """A transparent, rule-based forecast (not machine learning):
       * history  = up to 3 previous months that have data; baseline = their average per category
       * month already complete              -> projected = what was actually spent
       * no history                          -> projected = spend so far / days elapsed * days in month (pace)
       * spent so far <= baseline            -> projected = baseline (expect a typical month)
       * spent so far  > baseline            -> projected = pace (already running hot)
       * next month = average of this month's projection and the 2 months before it
       'Days elapsed' is the day of the latest transaction in the data."""
       
    latest = _latest_date(conn, user_id)
    if latest is None:
        return None
    latest_m = latest.strftime("%Y-%m")
    month = month or latest_m
    dim = calendar.monthrange(int(month[:4]), int(month[5:7]))[1]
    if month == latest_m:
        elapsed = latest.day
    elif month < latest_m:
        elapsed = dim
    else:
        elapsed = 0
        
    spent: dict[str, dict[str, int]] = defaultdict(dict)
    income: dict[str, int] = defaultdict(int)
    months_with_data = set()
    for r in conn.execute(
        "SELECT DATE_FORMAT(date, '%Y-%m') AS mo, category, "
        "SUM(CASE WHEN amount_cents < 0 THEN -amount_cents ELSE 0 END) AS spent, "
        "SUM(CASE WHEN amount_cents > 0 THEN amount_cents ELSE 0 END) AS income "
        "FROM transactions WHERE user_id = ? GROUP BY mo, category", (user_id,)
    ).fetchall():
        months_with_data.add(r["mo"])
        spent[r["category"]][r["mo"]] = r["spent"]
        income[r["mo"]] += r["income"]
    limits = {r["category"]: r["monthly_limit_cents"] for r in conn.execute(
        "SELECT category, monthly_limit_cents FROM budgets WHERE user_id = ?", (user_id,)
    ).fetchall()}
    
    prev = [mo for mo in (_month_add(month, -i) for i in (1, 2, 3)) if mo in months_with_data]
    
    cats, next_total = [], 0.0
    for cat, by_month in spent.items():
        if not any (by_month.values()):
            continue
        hist = [by_month.get(mo, 0) for mo in prev]
        s = by_month.get(month, 0)
        pace = s / elapsed * dim if elapsed else 0
        if elapsed >= dim:
            proj, basis = s, "actual"
        elif hist:
            baseline = sum(hist) / len(hist)
            proj, basis = (baseline, "history") if s <= baseline else (pace, "pace")
        else:
            proj, basis = pace, "pase"
            
        proj = max(proj, s)
        next_total += (proj + sum(hist[:2])) / (1 + len(hist[:2]))
        limit = limits.get(cat)
        status = ("no_budgets" if limit is None else "over" if s > limit
                  else "at_risk" if proj > limit else "ok")
        cats.append({"category": cat, "spent_so_far": s / 100, "projected": round(proj) / 100,
                     "budget": None if limit is None else limit / 100, "status": status, "basis": basis})
        
    cats.sort(key=lambda c: -c["projected"])
    
    inc_so_far = income.get(month, 0)
    hist_inc = [income.get(mo, 0) for mo in prev]
    proj_inc = max(inc_so_far, sum(hist_inc) / len(hist_inc)) if hist_inc and elapsed < dim else inc_so_far
    next_inc = (proj_inc + sum(hist_inc[:2])) / (1 + len(hist_inc[:2]))
    proj_spend = sum(c["projected"] for c in cats)
    return {
        "month": month, "days_elapsed": elapsed, "days_in_month": dim,
        "confidence": "low" if not prev else "medium" if len(prev) < 3 else "high",
        "method": "Averages up to 3 previous months per category, switching to your current pace "
                  "when you are already above that average.",
        "totals": {"spent_so_far": round(sum(c["spent_so_far"] for c in cats), 2),
                   "projected_spend": round(proj_spend, 2),
                   "projected_income": round(proj_inc) / 100,
                   "projected_net": round(proj_inc / 100 - proj_spend, 2)},
        "categories": cats,
        "next_month": {"month": _month_add(month, 1), "projected_spend": round(next_total) / 100,
                       "projected_income": round(next_inc) / 100, "projected_net": round(next_inc / 100 - next_total / 100, 2)},
        
    }
    
@app.get("/predictions")
def predictions(month: str | None = Query(None, pattern=r"^\d{4}-(0[1-9]|1[0-2])$"),
                user_id: int = Depends(current_user), conn=Depends(get_conn)):
    result = build_predictions(conn, user_id, month)
    if result is None:
        raise HTTPException(404, "No transactions yet; import a file or add one manually")
    return result

def build_trend(conn, user_id: int, end_month: str, months: int = 6) -> list[dict]:
    first = _month_add(end_month, -(months - 1))
    after = _month_add(end_month, 1)
    start, end = Date(int(first[:4]), int(first[5:7]), 1), Date(int(after[:4]), int(after[5:7]), 1)
    found = {r["mo"]: r for r in conn.execute(
        "SELECT DATE_FORMAT(date, '%Y-%m') As mo, "
        "SUM(CASE WHEN amount_cents > 0 THEN amount_cents ELSE 0 END) AS income,"
        "SUM(CASE WHEN amount_cents < 0 THEN -amount_cents ELSE 0 END) AS spent "
        "FROM transactions WHERE user_id = ? AND date >= ? AND date < ? GROUP BY mo",
        (user_id, start, end)
    ).fetchall()}
    out = []
    for i in range(months):
        mo = _month_add(first, i)
        r = found.get(mo)
        out.append({"month": mo, "income": (r["income"] if r else 0) / 100, "spent": (r["spent"] if r else 0) /100})
    
    return out

#--------------------------Dashboard: everything the home page needs-----------------------------------------

@app.get("/dashboard")
def dashboard(user_id: int = Depends(current_user), conn=Depends(get_conn)):
    pred = build_predictions(conn, user_id)
    if pred is None:
        return {"has_data": False}
    accounts = list_accounts(user_id=user_id, conn=conn)
    return {
        "has_data": True,
        "account_count": len(accounts),
        "transaction_count": sum(a["transactions"] for a in accounts),
        "balance": round(sum(a["balance"] for a in accounts), 2),
        "month": pred["month"],
        "summary": summary(month=pred["month"], user_id=user_id, conn=conn),
        "recent_transactions": list_transactions(
            from_ = None, to = None, category = None, account = None, fields = None,
            limit = 5, offset = 0, user_id = user_id, conn = conn) ["items"],
        "prediction": pred,
        "trend": build_trend(conn, user_id, pred["month"]),
        }

