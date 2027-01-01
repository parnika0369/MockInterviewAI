from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.db import User, get_db
from app.services.auth import hash_password, verify_password, create_token

router = APIRouter()

class RegisterInput(BaseModel):
    name: str = Field(min_length=1)
    email: str = Field(min_length=3)
    password: str = Field(min_length=6)

class LoginInput(BaseModel):
    email: str
    password: str

@router.post("/register")
def register(data: RegisterInput, db: Session = Depends(get_db)):
    email = data.email.strip().lower()
    if len(data.password.encode()) > 72:  # bcrypt's limit
        raise HTTPException(status_code=400, detail="Password is too long")
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(status_code=400, detail="Email already registered")
    user = User(name=data.name, email=email, password=hash_password(data.password))
    db.add(user)
    db.commit()
    return {"message": "Account created"}

@router.post("/login")
def login(data: LoginInput, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == data.email.strip().lower()).first()
    if (not user or len(data.password.encode()) > 72
            or not verify_password(data.password, user.password)):
        raise HTTPException(status_code=401, detail="Wrong email or password")
    return {"access_token": create_token(user.id), "token_type": "bearer"}





from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from jose import JWTError, jwt
from app.services.auth import SECRET_KEY, ALGORITHM

bearer = HTTPBearer()

def get_current_user(
    creds: HTTPAuthorizationCredentials = Depends(bearer),
    db: Session = Depends(get_db),
):
    try:
        payload = jwt.decode(creds.credentials, SECRET_KEY, algorithms=[ALGORITHM])
        user = db.get(User, int(payload["sub"]))
    except (JWTError, KeyError, ValueError):
        user = None
    if not user:
        raise HTTPException(status_code=401, detail="Please log in again")
    return user

optional_bearer = HTTPBearer(auto_error=False)

def get_optional_user(
    creds: HTTPAuthorizationCredentials = Depends(optional_bearer),
    db: Session = Depends(get_db),
):
    if creds is None:
        return None  # guest
    return get_current_user(creds, db)  # logged-in user