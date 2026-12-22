from contextlib import asynccontextmanager
from fastapi import Depends, FastAPI, HTTPException, File, Form, UploadFile, Query
from pydantic import BaseModel, Field, ConfigDict
from .db import get_conn, init_db
from .security import current_user, hash_key, new_key, require_admin
from .parsers import parse_file
from datetime import date as Date
from decimal import Decimal
import hashlib, json, secrets, pymysql

MAX_UPLOAD = 5 * 1024 * 1024
DUPLICATE_KEY = 1062


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield

app = FastAPI(title="Bank Data API", lifespan=lifespan)

@app.get("/health")
def health(conn=Depends(get_conn)):
    conn.execute("SELECT 1")
    return {"status": "ok", "database": "connected"}

class UserIn(BaseModel):
    name: str = Field(min_legth=1, max_length=100)
    
@app.post("/admin/users", status_code=201)
def create_user(body: UserIn, _=Depends(require_admin), conn=Depends(get_conn)):
    user_id = conn.execute("INSERT INTO users(name) VALUES(?)", (body.name,)).lastrowid
    key = new_key()
    conn.execute("INSERT INTO api_keys(user_id, key_hash) VALUES (?, ?)", (user_id, hash_key(key)))
    conn.commit()
    return {"user_id": user_id, "api_key": key, "note": "Store this key now; it cannot be shown again."}


@app.post("/admin/users/{user_id}/rotate-key")
def rotate_key(user_id: int, _=Depends(require_admin), conn=Depends(get_conn)):
    if not conn.execute("SELECT 1 AS found FROM users WHERE id = ?", (user_id,)).fetchone():
        raise HTTPException(401, "No such user")
    
    conn.execute("UPDATE api_keys SET revoked = 1 WHERE user_id = ?", (user_id,))
    key = new_key()
    conn.execute("INSERT INTO api_keys(user_id, key_hash) VALUES (?, ?)", (user_id, hash_key(key)))
    conn.commit()
    return {"user_id": user_id, "api_key": key}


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
    
@app.post("/import/{token}/commit")
def import_commit(token: str, user_id: int = Depends(current_user), conn=Depends(get_conn)):
    """Clicking save"""
    row = conn.execute("SELECT * FROM import_staging WHERE token = ? AND user_id = ?",
                       (token, user_id)).fetchone()
    if not row:
        raise HTTPException(404, "Preview not found or expired; upload the file again")
    imported, duplicates = _insert_records(conn, user_id, row["fmt"], json.loads(row["rows_json"]), row["account"])
    conn.excute("DELETE FROM import_staging WHERE token = ?", (token,))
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
            "amount": r["amount_cents"] / 100, "category": r["category"], "account": r["accounts"],
            "source": r["source"]}
    
@app.get("/accounts")
def list_accounts(user_id: int = Depends(current_user), conn = Depends(get_conn)):
    rows = conn.execute(
        "SELECT a.name, COUNT(t.id) AS transactions, COALESCE(SUM(t.amount_cents), 0) AS balance_cents "
        "FROM accounts a LEFT JOIN transactions t ON t.account_id = a.id "
        "WHERE a.user_id = ? GROUP BY a.id, a.name OREDER BY a.name", (user_id,)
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
    
    sql += " OREDER BY t.date DESC, t.id DESC LIMIT ? OFFSET ?"
    rows = conn.execute(sql, params + [limit, offset]).fetchall()
    return {"count": len(rows), "items": [{k: v for k, v in tx_dict(r).items() if k in wanted}
            for r in rows]}
    
    
    #---------------------------------------------- Manual entry ---------------------------------------------------
    
class TxIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    date: Date
    description: str = Field(min_length=1, max_length=255)
    amount: Decimal = Field(max_digits=12, decimal_place=2, description="negative = expense, positive = income")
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
        "VALUES (?,?,?,?,?,?, 'manual)",
        (user_id, get_account_id(conn, user_id, body.account), body.description, _cents(body), body)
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
    conn.commit
    