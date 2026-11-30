from sqlalchemy import Boolean, Column, ForeignKey, Integer, String
from sqlalchemy.orm import relationship

from src.app.database import Base


class Supplier(Base):
    __tablename__ = "suppliers"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), nullable=False)
    email = Column(String(254), nullable=False, unique=True)
    phone = Column(String(50), nullable=True)
    active = Column(Boolean, default=True, nullable=False)
    departments = relationship(
        "SupplierDepartment",
        cascade="all, delete-orphan",
        back_populates="supplier",
    )


class SupplierDepartment(Base):
    __tablename__ = "supplier_department_rows"

    id = Column(Integer, primary_key=True)
    supplier_id = Column(Integer, ForeignKey("suppliers.id"), nullable=False, index=True)
    department = Column(String(100), nullable=False)
    supplier = relationship("Supplier", back_populates="departments")
