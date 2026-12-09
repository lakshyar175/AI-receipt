"""Authentication primitives; no plaintext passwords or bearer tokens in database."""
import hashlib, hmac, secrets, os

def password_hash(password):
    salt=secrets.token_hex(16)
    digest=hashlib.pbkdf2_hmac('sha256',password.encode(),bytes.fromhex(salt),600_000).hex()
    return salt+':'+digest

def verify_password(password,stored):
    try:
        salt,expected=stored.split(':')
        actual=hashlib.pbkdf2_hmac('sha256',password.encode(),bytes.fromhex(salt),600_000).hex()
        return hmac.compare_digest(actual,expected)
    except (ValueError,TypeError,AttributeError): return False

def token(): return secrets.token_urlsafe(32)
def digest(value): return hashlib.sha256(value.encode()).hexdigest()
