from fastapi import Depends, HTTPException
from fastapi.security import OAuth2PasswordBearer
from app.db.database import get_db
from app.core.security import token_subject
from app.models.models import User

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login")

def current_user(token: str = Depends(oauth2_scheme), db = Depends(get_db)) -> User:
    subject = token_subject(token)
    if not subject:
        raise HTTPException(status_code=401, detail="Invalid or expired access token")
    user = db.get(User, int(subject))
    if not user:
        raise HTTPException(status_code=401, detail="User not found")
    return user
