from pydantic import BaseModel
from datetime import date

class UserCreate(BaseModel):
    email: str
    password: str

class TransactionCreate(BaseModel):
    amount: float
    type: str
    category: str
    date: date

class CategoryCreate(BaseModel):
    name: str
    type: str  # income / expense

class BudgetCreate(BaseModel):
    category: str
    limit: float
    month: str  # YYYY-MM
