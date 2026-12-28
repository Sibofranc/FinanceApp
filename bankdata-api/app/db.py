"""Simulated bank data's database connection"""
import os
from decimal import Decimal
import pymysql
from pymysql.constants import FIELD_TYPE
from pymysql.converters import conversions
from pymysql.cursors import DictCursor

TABLES = [
    """CREATE TABLE IF NOT EXISTS users(
    id INT AUTO_INCREMENT PRIMARY KEY, name VARCHAR(100) NOT NULL, 
    external_ref VARCHAR(128) NULL UNIQUE,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    
    """CREATE TABLE IF NOT EXISTS api_keys (id INT AUTO_INCREMENT PRIMARY KEY, user_id INT NOT NULL,
    key_hash CHAR(64) NOT NULL UNIQUE, revoked TINYINT(1) NOT NULL DEFAULT 0,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP, FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    
    """CREATE TABLE IF NOT EXISTS accounts (id INT AUTO_INCREMENT PRIMARY KEY, user_id INT NOT NULL, name VARCHAR(64) NOT NULL,
    UNIQUE KEY uq_account (user_id, name), FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE) ENGINE=InnoDB
    DEFAULT CHARSET=utf8mb4""",
    
    """CREATE TABLE IF NOT EXISTS transactions (id INT AUTO_INCREMENT PRIMARY KEY, user_id INT NOT NULL, account_id INT NOT NULL,
    date DATE NOT NULL, description VARCHAR(255) NOT NULL, amount_cents BIGINT NOT NULL, category VARCHAR(64) NOT NULL DEFAULT 'Uncategorized',
    source VARCHAR(10) NOT NULL, fingerprint CHAR(64) NULL, created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY uq_fingerprint (user_id, fingerprint), INDEX idx_tx_user_date (user_id, date), FOREIGN KEY (user_id) REFERENCES users(id) ON 
    DELETE CASCADE, FOREIGN KEY (account_id) REFERENCES accounts(id) ON DELETE CASCADE) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    
    """CREATE TABLE IF NOT EXISTS budgets (user_id INT NOT NULL, category VARCHAR(64) NOT NULL, monthly_limit_cents BIGINT NOT NULL, PRIMARY KEY
    (user_id, category), FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    
    """CREATE TABLE IF NOT EXISTS import_staging (token VARCHAR(64) PRIMARY KEY, user_id INT NOT NULL, filename VARCHAR(255), fmt VARCHAR(10) NOT NULL,
    account VARCHAR(64) NOT NULL, rows_json LONGTEXT NOT NULL, created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP, FOREIGN KEY (user_id) REFERENCES
    users(id) ON DELETE CASCADE) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    
]

def _decimal_to_number(value):
    """Turn the returned sql decimal to a number."""
    d = Decimal(value)
    return int(d) if d == d.to_integral_value() else float(d)

_CONV = conversions.copy()
_CONV[FIELD_TYPE.NEWDECIMAL] = _decimal_to_number

class Conn:
    """Wrapper for the connection"""
    
    def __init__(self, raw):
        self._raw = raw
        
    def execute(self, sql: str, params=None):
        cur = self._raw.cursor()
        if params:
            cur.execute(sql.replace("%", "%%").replace("?", "%s"), tuple(params))
        else:
            cur.execute(sql)
        
        return cur
    
    def commit(self):
        self._raw.commit()
        
    def close(self):
        self._raw.close()
        
def connect() -> Conn:
    raw = pymysql.connect(
        host=os.environ.get("DB_HOST", "localhost"),
        port=int(os.environ.get("DB_PORT", "3305")),
        user=os.environ.get("DB_USER", "bankdata_app"),
        password=os.environ.get("DB_PASSWORD", ""),
        database=os.environ.get("DB_NAME", "bankdata"),
        charset="utf8mb4",
        cursorclass=DictCursor,
        conv=_CONV,
        autocommit=False,
    )
    return Conn(raw)

def _ensure_column(conn, table: str, column: str, definition: str) -> None:
    exists = conn.execute(
        "SELECT COUNT(*) AS n FROM information_schema.COLUMNS "
        "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = ? AND COLUMN_NAME = ?", (table, column)
    ).fetchone()["n"]
    if not exists:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")

def init_db() -> None:
    conn = connect()
    for statement in TABLES:
        try:
            conn.execute(statement)
        except Exception:
            print("\nFAILED STATEMENT:\n", statement, "\n")
            raise
    
    _ensure_column(conn, "users", "external_ref", "VARCHAR(128) NULL UNIQUE")    
    conn.commit()
    conn.close()
    
def get_conn(): 
    """FastApi dependency: single connectio per user"""
    conn = connect()
    try:
        yield conn
    finally:
        conn.close()
