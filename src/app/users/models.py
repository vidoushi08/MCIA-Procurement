from sqlalchemy import Boolean, Column, Integer, String
from src.app.database import Base

class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    full_name = Column(String(100), nullable=False)
    email = Column(String(100), unique=True, index=True, nullable=False)
    department = Column(String(100), nullable=False)
    role = Column(String(50), nullable=False)
    password_hash = Column(String(255), nullable=True)
    active = Column(Boolean, default=True, nullable=False)
