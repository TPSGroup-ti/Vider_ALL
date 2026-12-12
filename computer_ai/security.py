from __future__ import annotations
import hashlib, hmac, secrets
from typing import Any

def hash_password(password: str) -> str:
    if len(password) < 10:
        raise ValueError("Password must contain at least 10 characters")
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 310_000)
    return "pbkdf2_sha256$310000$" + salt.hex() + "$" + digest.hex()

def verify_password(password: str, encoded: str) -> bool:
    try:
        scheme, rounds, salt_hex, digest_hex = encoded.split("$", 3)
        if scheme != "pbkdf2_sha256": return False
        digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt_hex), int(rounds))
        return hmac.compare_digest(digest.hex(), digest_hex)
    except (ValueError, TypeError): return False

def hash_api_key(api_key: str) -> str:
    return hashlib.sha256(api_key.encode()).hexdigest()

def validate_action(action: str, params: dict[str, Any]) -> dict[str, Any]:
    rules = {"click": {"x","y"}, "type": {"text"}, "scroll": {"delta_y"},
             "screenshot": set(), "wait": {"seconds"}, "copy": set()}
    if action not in rules: raise ValueError("Unsupported or destructive desktop action")
    if set(params) - rules[action]: raise ValueError("Unexpected action parameters")
    if action == "click":
        if not all(isinstance(params.get(k), int) and 0 <= params[k] <= 10000 for k in ("x","y")):
            raise ValueError("click requires integer x/y coordinates between 0 and 10000")
    elif action == "type":
        value = params.get("text")
        if not isinstance(value, str) or not value or len(value) > 2000:
            raise ValueError("type requires text of 1-2000 characters")
    elif action == "scroll":
        value = params.get("delta_y")
        if not isinstance(value, int) or not -3000 <= value <= 3000:
            raise ValueError("scroll delta_y must be between -3000 and 3000")
    elif action == "wait":
        value = params.get("seconds", 1)
        if not isinstance(value, (int,float)) or not 0 <= value <= 10:
            raise ValueError("wait seconds must be between 0 and 10")
        params = {"seconds": value}
    return {"action": action, "params": params}
