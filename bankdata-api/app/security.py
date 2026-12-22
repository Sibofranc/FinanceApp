"""API-KEY authentication. One kwy per user, so the user id always 
come from the key and not the URL or request body."""
import hashlib, os, secrets
from fastapi import Depends, HTTPException, Security
from fastapi.security import APIKeyHeader
from .db import get_conn

api_key_header = APIKeyHeader(name="X-Api-Key", scheme_name="UserApiKey",auto_error=False)
admin_key_header = APIKeyHeader(name="X-Admin-Key", scheme_name="AdminKey",auto_error=False)

def hash_key(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()

def new_key() -> str:
    return "fk_"+ secrets.token_urlsafe(32)

def current_user(key: str | None = Security(api_key_header), conn=Depends(get_conn)) -> int:
    """Returnig the user's id that owns the key or throw a 401."""
    if not key:
        raise HTTPException(401, "Missing X-Api-Key header")
    row = conn.execute(
        "SELECT user_id FROM api_keys WHERE key_hash = ? AND `revoked` = 0",
        (hash_key(key),)).fetchone()
    if row is None:
        raise HTTPException(401, "Invalid API key")
    return row["user_id"]

def require_admin(key: str | None = Security(admin_key_header)) -> None:
    """Dependency for the endpoints creating users and keys."""
    admin = os.environ.get("ADMIN_KEY")
    if not admin:
        raise HTTPException(503, "Admin endpoints disabled: set the ADMIN_KEY environment variable")
    
    if not key or not secrets.compare_digest(key.encode(), admin.encode()):
        raise HTTPException(401, "Invalid admin key")