from typing import Optional

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator

ROLES = ("STAFF", "DEPT_HEAD", "ADMIN")


class UserBase(BaseModel):
    full_name: str
    email: EmailStr
    department: str
    role: str  # "STAFF", "DEPT_HEAD", or "ADMIN"
    phone_number: Optional[str] = None
    extension: Optional[str] = None
    job_title: Optional[str] = None
    office: Optional[str] = None


class UserCreate(UserBase):
    password: Optional[str] = Field(default=None, min_length=8)


class UserUpdate(UserBase):
    active: bool = True
    password: Optional[str] = Field(default=None, min_length=8)


class UserSelfUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    full_name: Optional[str] = Field(default=None, min_length=1, max_length=100)
    email: Optional[EmailStr] = None
    department: Optional[str] = Field(default=None, min_length=1, max_length=100)
    phone_number: Optional[str] = Field(default=None, max_length=50)
    extension: Optional[str] = Field(default=None, max_length=20)
    job_title: Optional[str] = Field(default=None, max_length=100)
    office: Optional[str] = Field(default=None, max_length=100)
    current_password: Optional[str] = None
    new_password: Optional[str] = Field(default=None, min_length=8)

    @field_validator("full_name")
    @classmethod
    def strip_full_name(cls, value):
        if value is None:
            raise ValueError("Full name cannot be blank")
        value = value.strip()
        if not value:
            raise ValueError("Full name cannot be blank")
        return value

    @field_validator("email")
    @classmethod
    def require_email(cls, value):
        if value is None:
            raise ValueError("Email cannot be blank")
        return value

    @field_validator("department")
    @classmethod
    def strip_department(cls, value):
        if value is None or not value.strip():
            raise ValueError("Department cannot be blank")
        return value.strip()

    @field_validator("phone_number", "extension", "job_title", "office")
    @classmethod
    def strip_optional_text(cls, value):
        return value.strip() or None if value is not None else value

    @model_validator(mode="after")
    def require_updates_and_password_pair(self):
        profile_fields = {
            "full_name", "email", "department", "phone_number",
            "extension", "job_title", "office",
        }
        if not (self.model_fields_set & profile_fields) and self.new_password is None:
            raise ValueError("Provide at least one profile change")
        if self.new_password and not self.current_password:
            raise ValueError("Enter your current password to change your password")
        return self


class UserResponse(UserBase):
    id: int
    active: bool = True

    class Config:
        from_attributes = True


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class LoginResponse(BaseModel):
    token: str
    user: UserResponse
