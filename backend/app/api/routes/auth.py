from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from app.models.user import User, get_db
from app.core.auth import get_password_hash, verify_password, create_access_token
from app.config import get_settings
from pydantic import BaseModel

router = APIRouter(prefix="/auth", tags=["Authentication"])
settings = get_settings()

class UserAuth(BaseModel):
    username: str
    password: str

@router.post("/register", status_code=status.HTTP_201_CREATED)
def register(auth_data: UserAuth, db: Session = Depends(get_db)):
    # Check if user already exists
    db_user = db.query(User).filter(User.username == auth_data.username).first()
    if db_user:
        raise HTTPException(status_code=400, detail="Username already registered")
    
    # Create new user
    hashed_password = get_password_hash(auth_data.password)
    new_user = User(username=auth_data.username, hashed_password=hashed_password)
    db.add(new_user)
    db.commit()
    db.refresh(new_user)
    
    return {"message": "User registered successfully", "username": auth_data.username}

@router.post("/login")
def login(auth_data: UserAuth, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.username == auth_data.username).first()
    
    if not user or not verify_password(auth_data.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    access_token = create_access_token(data={"sub": user.username})
    return {"access_token": access_token, "token_type": "bearer"}
