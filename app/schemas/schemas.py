from datetime import date
from pydantic import BaseModel, EmailStr, Field, ConfigDict

class RegisterIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)

class LoginIn(BaseModel):
    email: EmailStr
    password: str

class ProfileIn(BaseModel):
    age: int | None = Field(default=None, ge=13, le=120)
    employment_status: str | None = None
    occupation: str | None = None
    monthly_income: float = Field(default=0, ge=0)
    current_savings: float = Field(default=0, ge=0)
    existing_debt: float = Field(default=0, ge=0)
    monthly_debt_payment: float = Field(default=0, ge=0)
    primary_goal: str | None = None

class TransactionIn(BaseModel):
    kind: str
    amount: float = Field(gt=0)
    category: str = "Other"
    description: str = ""
    transaction_date: date

class BudgetIn(BaseModel):
    category: str
    amount: float = Field(gt=0)
    month: str = Field(pattern=r"^\d{4}-\d{2}$")

class GoalIn(BaseModel):
    title: str
    target_amount: float = Field(gt=0)
    current_amount: float = Field(default=0, ge=0)
    target_date: date | None = None

class MessageIn(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    conversation_id: int | None = None

class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)
