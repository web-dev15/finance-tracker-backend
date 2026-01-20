from fastapi import FastAPI, Depends
from sqlalchemy.orm import Session
from database import SessionLocal, engine
import models, schemas, auth
from fastapi import Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from jose import jwt
from datetime import datetime, date as date_class

models.Base.metadata.create_all(bind=engine)

app = FastAPI()
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://127.0.0.1:5500",
        "http://localhost:5500",
        "http://127.0.0.1:8000"
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

def get_current_user(token: str = Header(...)):
    try:
        payload = jwt.decode(token, auth.SECRET_KEY, algorithms=[auth.ALGORITHM])
        return payload["user_id"]
    except:
        raise HTTPException(status_code=401, detail="Invalid token")

@app.post("/register")
def register(user: schemas.UserCreate, db: Session = Depends(get_db)):
    existing = db.query(models.User).filter(models.User.email == user.email).first()
    if existing:
        raise HTTPException(status_code=400, detail="Email already registered")

    hashed = auth.hash_password(user.password)
    new_user = models.User(email=user.email, password=hashed)
    db.add(new_user)
    db.commit()
    
    # Auto-login after registration
    token = auth.create_access_token({"user_id": new_user.id})
    return {"message": "User registered successfully", "access_token": token, "user_id": new_user.id}

@app.post("/login")
def login(user: schemas.UserCreate, db: Session = Depends(get_db)):
    db_user = db.query(models.User).filter(models.User.email == user.email).first()
    if not db_user or not auth.verify_password(user.password, db_user.password):
        raise HTTPException(status_code=401, detail="Invalid credentials")

    token = auth.create_access_token({"user_id": db_user.id})
    return {"access_token": token, "user_id": db_user.id}

@app.post("/transaction")
def add_transaction(
    t: schemas.TransactionCreate,
    user_id: int = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    tr = models.Transaction(
        user_id=user_id,
        amount=t.amount,
        type=t.type,
        category=t.category,
        date=t.date
    )
    db.add(tr)
    db.commit()
    return {"message": "Transaction added"}



@app.get("/transactions")
def get_transactions(
    user_id: int = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    return db.query(models.Transaction).filter(models.Transaction.user_id == user_id).all()


@app.get("/summary/{user_id}")
def summary(user_id: int, db: Session = Depends(get_db)):
    income = db.query(models.Transaction)\
        .filter(models.Transaction.user_id == user_id,
                models.Transaction.type == "income")\
        .with_entities(models.Transaction.amount).all()

    expense = db.query(models.Transaction)\
        .filter(models.Transaction.user_id == user_id,
                models.Transaction.type == "expense")\
        .with_entities(models.Transaction.amount).all()

    total_income = sum(i[0] for i in income)
    total_expense = sum(e[0] for e in expense)

    return {
        "total_income": total_income,
        "total_expense": total_expense,
        "balance": total_income - total_expense
    }

@app.delete("/transaction/{transaction_id}")
def delete_transaction(transaction_id: int, db: Session = Depends(get_db)):
    transaction = db.query(models.Transaction)\
        .filter(models.Transaction.id == transaction_id)\
        .first()

    if not transaction:
        return {"error": "Transaction not found"}

    db.delete(transaction)
    db.commit()
    return {"message": "Transaction deleted"}

@app.put("/transaction/{transaction_id}")
def update_transaction(transaction_id: int, t: schemas.TransactionCreate,
                       db: Session = Depends(get_db)):

    transaction = db.query(models.Transaction)\
        .filter(models.Transaction.id == transaction_id)\
        .first()

    if not transaction:
        return {"error": "Transaction not found"}

    transaction.amount = t.amount
    transaction.type = t.type
    transaction.category = t.category
    transaction.date = t.date

    db.commit()
    return {"message": "Transaction updated"}
@app.get("/chart/expense-category/{user_id}")
def expense_by_category(user_id: int, db: Session = Depends(get_db)):
    result = db.query(
        models.Transaction.category,
        models.Transaction.amount
    ).filter(
        models.Transaction.user_id == user_id,
        models.Transaction.type == "expense"
    ).all()

    data = {}
    for category, amount in result:
        data[category] = data.get(category, 0) + amount

    return data

# ==================== MONTHLY VIEW ENDPOINTS ====================
@app.get("/transactions/month/{year}/{month}")
def get_monthly_transactions(
    year: int,
    month: int,
    user_id: int = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    transactions = db.query(models.Transaction).filter(
        models.Transaction.user_id == user_id,
        models.Transaction.date >= date_class(year, month, 1),
        models.Transaction.date < date_class(year, month + 1, 1) if month < 12 else date_class(year + 1, 1, 1)
    ).all()
    
    income = sum(t.amount for t in transactions if t.type == "income")
    expense = sum(t.amount for t in transactions if t.type == "expense")
    
    return {
        "year": year,
        "month": month,
        "total_income": income,
        "total_expense": expense,
        "savings": income - expense,
        "transactions": transactions
    }

# ==================== CATEGORY ENDPOINTS ====================
@app.post("/category")
def create_category(
    category: schemas.CategoryCreate,
    user_id: int = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    new_category = models.Category(
        user_id=user_id,
        name=category.name,
        type=category.type
    )
    db.add(new_category)
    db.commit()
    return {"message": "Category created", "id": new_category.id}

@app.get("/categories")
def get_categories(
    user_id: int = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    categories = db.query(models.Category).filter(models.Category.user_id == user_id).all()
    return categories

# ==================== BUDGET ENDPOINTS ====================
@app.post("/budget")
def set_budget(
    budget: schemas.BudgetCreate,
    user_id: int = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    existing = db.query(models.Budget).filter(
        models.Budget.user_id == user_id,
        models.Budget.category == budget.category,
        models.Budget.month == budget.month
    ).first()

    if existing:
        existing.limit = budget.limit
        db.commit()
        return {"message": "Budget updated", "id": existing.id}

    new_budget = models.Budget(
        user_id=user_id,
        category=budget.category,
        limit=budget.limit,
        month=budget.month
    )
    db.add(new_budget)
    db.commit()
    return {"message": "Budget created", "id": new_budget.id}

@app.get("/budget-status/{year}/{month}")
def get_budget_status(
    year: int,
    month: int,
    user_id: int = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    month_str = f"{year}-{month:02d}"
    
    budgets = db.query(models.Budget).filter(
        models.Budget.user_id == user_id,
        models.Budget.month == month_str
    ).all()

    transactions = db.query(models.Transaction).filter(
        models.Transaction.user_id == user_id,
        models.Transaction.type == "expense",
        models.Transaction.date >= date_class(year, month, 1),
        models.Transaction.date < date_class(year, month + 1, 1) if month < 12 else date_class(year + 1, 1, 1)
    ).all()

    category_spending = {}
    for t in transactions:
        category_spending[t.category] = category_spending.get(t.category, 0) + t.amount

    budget_status = []
    for budget in budgets:
        spent = category_spending.get(budget.category, 0)
        percentage = (spent / budget.limit * 100) if budget.limit > 0 else 0
        warning = "⚠️ EXCEEDED" if spent > budget.limit else "⚠️ WARNING" if percentage >= 80 else "✅ OK"
        
        budget_status.append({
            "category": budget.category,
            "budget_limit": budget.limit,
            "spent": spent,
            "remaining": budget.limit - spent,
            "percentage": round(percentage, 2),
            "status": warning
        })

    return budget_status
