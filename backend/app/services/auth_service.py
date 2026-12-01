import os
from datetime import datetime,timedelta,timezone
import jwt
from fastapi import Depends,HTTPException,status
from fastapi.security import HTTPBearer,HTTPAuthorizationCredentials
import hashlib, hmac, secrets
from sqlalchemy.orm import Session
from app.database.connection import get_db
from app.database.models import User

SECRET=os.getenv('JWT_SECRET','dev-only-change-this-secret')
security=HTTPBearer(auto_error=False)
def hash_password(value):
    salt=secrets.token_hex(16)
    return salt+':'+hashlib.pbkdf2_hmac('sha256',value.encode(),bytes.fromhex(salt),310000).hex()
def verify_password(value,hashed):
    try:
        salt,digest=hashed.split(':')
        return hmac.compare_digest(hashlib.pbkdf2_hmac('sha256',value.encode(),bytes.fromhex(salt),310000).hex(),digest)
    except (ValueError,AttributeError):return False
def make_token(user):
    return jwt.encode({'sub':str(user.id),'role':user.role,'exp':datetime.now(timezone.utc)+timedelta(hours=8)},SECRET,algorithm='HS256')
def current_user(creds:HTTPAuthorizationCredentials|None=Depends(security),db:Session=Depends(get_db)):
    if not creds: raise HTTPException(401,'Authentication required')
    try: payload=jwt.decode(creds.credentials,SECRET,algorithms=['HS256']); uid=int(payload['sub'])
    except Exception: raise HTTPException(401,'Invalid or expired token')
    user=db.get(User,uid)
    if not user: raise HTTPException(401,'User not found')
    return user
def require_staff(user=Depends(current_user)):
    if user.role not in ('admin','agent'): raise HTTPException(403,'Staff access required')
    return user
def is_owner(user,customer_id): return user.role in ('admin','agent') or user.customer_id==customer_id
def ensure_owner(user,customer_id):
    if not is_owner(user,customer_id): raise HTTPException(403,'Not authorized for this customer')
