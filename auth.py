# auth.py
import streamlit as st
from passlib.context import CryptContext
from sqlalchemy.exc import IntegrityError
from db import SessionLocal
from models import User

# Use pbkdf2_sha256 to avoid bcrypt native dependency and 72-byte limit
pwd = CryptContext(schemes=["pbkdf2_sha256"], deprecated="auto")

def hash_password(password: str) -> str:
    if isinstance(password, bytes):
        password = password.decode("utf-8", errors="ignore")
    return pwd.hash(password)

def verify_password(plain: str, hashed: str) -> bool:
    if isinstance(plain, bytes):
        plain = plain.decode("utf-8", errors="ignore")
    return pwd.verify(plain, hashed)

def register_user(username: str, password: str, email: str = None):
    # normalize email: treat empty string as None so multiple users can omit email
    if email is not None:
        email = email.strip() or None

    db = SessionLocal()
    try:
        user = User(username=username, email=email, password_hash=hash_password(password))
        db.add(user)
        db.commit()
        db.refresh(user)
        return user  # still return the created user (truthy)
    except IntegrityError:
        db.rollback()
        return None
    finally:
        db.close()


def authenticate_user(username: str, password: str):
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.username == username).first()
        if user and verify_password(password, user.password_hash):
            return user
        return None
    finally:
        db.close()

def login_user_in_session(user):
    st.session_state['user_id'] = user.id
    st.session_state['username'] = user.username
    st.session_state['authenticated'] = True

def logout_user():
    for k in ('user_id','username','authenticated'):
        if k in st.session_state:
            del st.session_state[k]
