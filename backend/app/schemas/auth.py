import uuid
from typing import Annotated

from pydantic import BaseModel, EmailStr, StringConstraints

from app.core.constants import UserRole

Password = Annotated[str, StringConstraints(min_length=10, max_length=128)]
BusinessName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=120)]


class RegisterRequest(BaseModel):
    business_name: BusinessName
    email: EmailStr
    password: Password


class LoginRequest(BaseModel):
    email: EmailStr
    # En el login no se exige longitud mínima: solo se compara con lo guardado.
    password: Annotated[str, StringConstraints(min_length=1, max_length=128)]


class CreateOperatorRequest(BaseModel):
    email: EmailStr
    password: Password


class UserOut(BaseModel):
    id: uuid.UUID
    email: str
    role: UserRole


class BusinessSummary(BaseModel):
    code: str
    name: str


class AuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserOut
    business: BusinessSummary


class MeResponse(BaseModel):
    user: UserOut
    business: BusinessSummary


class OperatorUserOut(BaseModel):
    id: uuid.UUID
    email: str
    role: UserRole
    is_active: bool