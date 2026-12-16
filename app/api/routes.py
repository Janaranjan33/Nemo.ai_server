import os, re
from datetime import date
from collections import Counter
import fitz
Session = object
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File
from app.db.database import get_db, desc
from app.models.models import User, Transaction, Budget, SavingsGoal, Conversation, Message, NotificationPreference
from app.schemas.schemas import RegisterIn, LoginIn, ProfileIn, TransactionIn, BudgetIn, GoalIn, MessageIn
from app.core.security import hash_password, verify_password, create_access_token
from app.core.config import settings
from app.api.deps import current_user
from app.services.finance import monthly_summary

router = APIRouter(prefix="/api")

@router.post("/auth/register")
def register(data: RegisterIn, db = Depends(get_db)):
    if db.query(User).filter(User.email == data.email.lower()).first():
        raise HTTPException(409, "An account with this email already exists")
    user = User(name=data.name.strip(), email=data.email.lower(), password_hash=hash_password(data.password))
    db.add(user); db.commit(); db.refresh(user)
    return {"access_token": create_access_token(str(user.id)), "token_type": "bearer", "user": {"id": user.id, "name": user.name, "email": user.email}}

@router.post("/auth/login")
def login(data: LoginIn, db = Depends(get_db)):
    user = db.query(User).filter(User.email == data.email.lower()).first()
    if not user or not verify_password(data.password, user.password_hash):
        raise HTTPException(401, "Incorrect email or password")
    return {"access_token": create_access_token(str(user.id)), "token_type": "bearer", "user": {"id": user.id, "name": user.name, "email": user.email}}

@router.get("/me")
def me(user: User = Depends(current_user)):
    return {"id": user.id, "name": user.name, "email": user.email, "age": user.age,
            "employment_status": user.employment_status, "occupation": user.occupation,
            "monthly_income": user.monthly_income, "current_savings": user.current_savings,
            "existing_debt": user.existing_debt, "monthly_debt_payment": user.monthly_debt_payment,
            "primary_goal": user.primary_goal, "onboarding_complete": user.onboarding_complete}

@router.put("/onboarding")
def save_onboarding(data: ProfileIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    for key, value in data.model_dump().items(): setattr(user, key, value)
    user.onboarding_complete = True
    db.commit(); db.refresh(user)
    return {"message": "Financial profile saved", "onboarding_complete": True}

@router.get("/dashboard")
def dashboard(month: str | None = None, db: Session = Depends(get_db), user: User = Depends(current_user)):
    month = month or date.today().strftime("%Y-%m")
    summary = monthly_summary(db, user.id, month)
    recent = db.query(Transaction).filter(Transaction.user_id == user.id).order_by(desc(Transaction.transaction_date), desc(Transaction.id)).limit(8).all()
    goals = db.query(SavingsGoal).filter(SavingsGoal.user_id == user.id).all()
    insights = []
    if summary["income"] and summary["expenses"] > summary["income"]:
        insights.append("Your recorded expenses are higher than your income this month. Review flexible spending before making new commitments.")
    if summary["expense_breakdown"]:
        largest = max(summary["expense_breakdown"], key=lambda x: x["amount"])
        insights.append(f"Your largest recorded expense category this month is {largest['category']}.")
    return {**summary, "profile_income_estimate": user.monthly_income, "current_savings": user.current_savings,
            "existing_debt": user.existing_debt, "recent_transactions": [transaction_dict(t) for t in recent],
            "goals": [goal_dict(g) for g in goals], "insights": insights}

def transaction_dict(t):
    return {"id": t.id, "kind": t.kind, "amount": t.amount, "category": t.category,
            "description": t.description, "transaction_date": t.transaction_date.isoformat(),
            "source": t.source, "verified": t.verified}

def goal_dict(g):
    return {"id": g.id, "title": g.title, "target_amount": g.target_amount,
            "current_amount": g.current_amount, "target_date": g.target_date.isoformat() if g.target_date else None}

@router.get("/transactions")
def list_transactions(db: Session = Depends(get_db), user: User = Depends(current_user)):
    rows = db.query(Transaction).filter(Transaction.user_id == user.id).order_by(desc(Transaction.transaction_date), desc(Transaction.id)).all()
    return [transaction_dict(t) for t in rows]

@router.post("/transactions")
def create_transaction(data: TransactionIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    if data.kind not in ("income", "expense"): raise HTTPException(400, "kind must be income or expense")
    row = Transaction(user_id=user.id, **data.model_dump(), source="manual", verified=True)
    db.add(row); db.commit(); db.refresh(row)
    return transaction_dict(row)

@router.put("/transactions/{transaction_id}")
def update_transaction(transaction_id: int, data: TransactionIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    row = db.query(Transaction).filter(Transaction.id == transaction_id, Transaction.user_id == user.id).first()
    if not row: raise HTTPException(404, "Transaction not found")
    if data.kind not in ("income", "expense"): raise HTTPException(400, "kind must be income or expense")
    for k,v in data.model_dump().items(): setattr(row,k,v)
    db.commit(); db.refresh(row); return transaction_dict(row)

@router.delete("/transactions/{transaction_id}")
def delete_transaction(transaction_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    row = db.query(Transaction).filter(Transaction.id == transaction_id, Transaction.user_id == user.id).first()
    if not row: raise HTTPException(404, "Transaction not found")
    db.delete(row); db.commit(); return {"message": "Transaction deleted"}

@router.get("/budgets")
def list_budgets(month: str | None = None, db: Session = Depends(get_db), user: User = Depends(current_user)):
    q = db.query(Budget).filter(Budget.user_id == user.id)
    if month: q = q.filter(Budget.month == month)
    return [{"id": b.id, "category": b.category, "amount": b.amount, "month": b.month} for b in q.all()]

@router.post("/budgets")
def create_budget(data: BudgetIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    row = db.query(Budget).filter(Budget.user_id == user.id, Budget.category == data.category, Budget.month == data.month).first()
    if row: row.amount = data.amount
    else: row = Budget(user_id=user.id, **data.model_dump()); db.add(row)
    db.commit(); db.refresh(row)
    return {"id": row.id, "category": row.category, "amount": row.amount, "month": row.month}

@router.delete("/budgets/{budget_id}")
def delete_budget(budget_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    row = db.query(Budget).filter(Budget.id == budget_id, Budget.user_id == user.id).first()
    if not row: raise HTTPException(404, "Budget not found")
    db.delete(row); db.commit(); return {"message": "Budget deleted"}

@router.get("/goals")
def list_goals(db: Session = Depends(get_db), user: User = Depends(current_user)):
    return [goal_dict(g) for g in db.query(SavingsGoal).filter(SavingsGoal.user_id == user.id).all()]

@router.post("/goals")
def create_goal(data: GoalIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    row = SavingsGoal(user_id=user.id, **data.model_dump()); db.add(row); db.commit(); db.refresh(row); return goal_dict(row)

@router.delete("/goals/{goal_id}")
def delete_goal(goal_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    row = db.query(SavingsGoal).filter(SavingsGoal.id == goal_id, SavingsGoal.user_id == user.id).first()
    if not row: raise HTTPException(404, "Goal not found")
    db.delete(row); db.commit(); return {"message": "Goal deleted"}

@router.post("/statements/upload")
async def upload_statement(file: UploadFile = File(...), db: Session = Depends(get_db), user: User = Depends(current_user)):
    if file.content_type != "application/pdf" or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(400, "Please upload a PDF bank statement")
    content = await file.read()
    if len(content) > 10 * 1024 * 1024: raise HTTPException(413, "PDF must be 10 MB or smaller")
    try:
        doc = fitz.open(stream=content, filetype="pdf")
        text = "\n".join(page.get_text() for page in doc)
    except Exception:
        raise HTTPException(422, "We could not read this PDF. Try an unlocked, text-based bank statement.")
    if not text.strip(): raise HTTPException(422, "This PDF has no extractable text. OCR support is not enabled in this starter version.")
    # Conservative candidate extraction: user must review and confirm every row.
    candidates = []
    date_re = re.compile(r"(\d{1,2}[/-]\d{1,2}[/-]\d{2,4}|\d{4}-\d{2}-\d{2})")
    amount_re = re.compile(r"(?:₹|INR\s*)?([0-9,]+\.\d{2})")
    for line in text.splitlines():
        dm, am = date_re.search(line), amount_re.search(line)
        if dm and am:
            try:
                raw = dm.group(1)
                dt = date.fromisoformat(raw) if "-" in raw and len(raw) == 10 and raw[4] == "-" else date.fromisoformat("20" + raw[6:8] + "-" + raw[3:5] + "-" + raw[:2]) if "/" in raw and len(raw.split("/")[-1]) == 2 else date.fromisoformat(raw[6:10] + "-" + raw[3:5] + "-" + raw[:2])
                amount = float(am.group(1).replace(",", ""))
                description = line.replace(dm.group(1), "").replace(am.group(0), "").strip()[:200] or "Statement transaction"
                kind = "expense" if any(x in line.lower() for x in ["debit", "dr", "withdraw", "purchase", "upi-"]) else "income"
                candidates.append({"transaction_date": dt.isoformat(), "description": description, "amount": amount, "kind": kind, "category": "Other", "verified": False})
            except Exception: continue
    return {"filename": file.filename, "status": "review_required", "extracted_text_preview": text[:1500],
            "transactions": candidates[:200], "message": "Review these candidate transactions. The parser is heuristic; confirm and correct them before saving."}

@router.post("/statements/confirm")
def confirm_statement(data: list[TransactionIn], db: Session = Depends(get_db), user: User = Depends(current_user)):
    created = []
    for item in data:
        if item.kind not in ("income", "expense"): continue
        row = Transaction(user_id=user.id, **item.model_dump(), source="statement", verified=True)
        db.add(row); created.append(row)
    db.commit()
    return {"created": len(created), "message": "Reviewed transactions saved"}

@router.get("/conversations")
def conversations(db: Session = Depends(get_db), user: User = Depends(current_user)):
    rows = db.query(Conversation).filter(Conversation.user_id == user.id).order_by(desc(Conversation.created_at)).all()
    return [{"id": c.id, "title": c.title, "created_at": c.created_at.isoformat()} for c in rows]

@router.get("/conversations/{conversation_id}")
def conversation_detail(conversation_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    c = db.query(Conversation).filter(Conversation.id == conversation_id, Conversation.user_id == user.id).first()
    if not c: raise HTTPException(404, "Conversation not found")
    messages = db.query(Message).filter(Message.conversation_id == c.id).all()
    return {"id": c.id, "title": c.title, "messages": [{"id": m.id, "role": m.role, "content": m.content} for m in messages]}

@router.delete("/conversations/{conversation_id}")
def delete_conversation(conversation_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    c = db.query(Conversation).filter(Conversation.id == conversation_id, Conversation.user_id == user.id).first()
    if not c: raise HTTPException(404, "Conversation not found")
    db.delete(c); db.commit(); return {"message": "Conversation deleted"}

@router.post("/nemo/chat")
def nemo_chat(data: MessageIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    conv = db.get(Conversation, data.conversation_id) if data.conversation_id else None
    if conv and conv.user_id != user.id: raise HTTPException(404, "Conversation not found")
    if not conv:
        conv = Conversation(user_id=user.id, title=data.message[:55]); db.add(conv); db.commit(); db.refresh(conv)
    db.add(Message(conversation_id=conv.id, role="user", content=data.message)); db.commit()
    month = date.today().strftime("%Y-%m")
    summary = monthly_summary(db, user.id, month)
    answer = None
    if settings.openai_api_key:
        try:
            from openai import OpenAI
            history = db.query(Message).filter(Message.conversation_id == conv.id).order_by(Message.id).all()[-12:]
            client = OpenAI(api_key=settings.openai_api_key)
            response = client.chat.completions.create(model=settings.openai_model, messages=[
                {"role":"system", "content": "You are Nemo, a friendly personal finance companion. Use only the supplied financial facts for numeric claims. Never invent balances. Explain uncertainty, avoid guarantees, and do not present yourself as a licensed financial advisor. Financial context: " + str(summary) + "; profile monthly income estimate: " + str(user.monthly_income) + "; savings: " + str(user.current_savings) + "; debt: " + str(user.existing_debt)},
                *[{"role": m.role, "content": m.content} for m in history]
            ])
            answer = response.choices[0].message.content
        except Exception:
            answer = None
    if not answer:
        q = data.message.lower()
        if "left" in q or "available" in q or "balance" in q:
            answer = f"For {month}, your recorded income is ₹{summary['income']:,.2f} and recorded expenses are ₹{summary['expenses']:,.2f}. That leaves ₹{summary['available']:,.2f} based on transactions entered so far. This is not a live bank balance."
        elif "spend" in q or "expense" in q or "where" in q:
            if summary["expense_breakdown"]:
                top = sorted(summary["expense_breakdown"], key=lambda x:x["amount"], reverse=True)[:3]
                answer = "Your top recorded expense categories this month are " + ", ".join(f"{x['category']} (₹{x['amount']:,.2f})" for x in top) + ". I can give more specific suggestions if you add budgets and categorize any 'Other' transactions."
            else: answer = "I don't have enough recorded expenses for this month yet. Add a few transactions or upload a statement and review the extracted entries, then I can identify spending patterns."
        elif "save" in q:
            answer = f"Your recorded income this month is ₹{summary['income']:,.2f}, with ₹{summary['expenses']:,.2f} in expenses. A practical starting point is to choose a realistic fixed savings amount after essentials and debt repayments. I can calculate a target once your recurring commitments are recorded."
        else:
            answer = "I'm Nemo! I can help explain your recorded income, expenses, budgets and savings goals. Try asking 'Where am I spending most?' or 'How much do I have left this month?' My answers are based on information you've entered, not live bank data."
    db.add(Message(conversation_id=conv.id, role="assistant", content=answer)); db.commit()
    return {"conversation_id": conv.id, "title": conv.title, "reply": answer}


@router.get("/settings/notifications")
def get_notification_preferences(db: Session = Depends(get_db), user: User = Depends(current_user)):
    pref = db.query(NotificationPreference).filter(NotificationPreference.user_id == user.id).first()
    if not pref:
        pref = NotificationPreference(user_id=user.id); db.add(pref); db.commit(); db.refresh(pref)
    return {"budget_alerts": pref.budget_alerts, "savings_reminders": pref.savings_reminders, "monthly_summary": pref.monthly_summary}

@router.put("/settings/notifications")
def update_notification_preferences(data: dict, db: Session = Depends(get_db), user: User = Depends(current_user)):
    allowed = {"budget_alerts", "savings_reminders", "monthly_summary"}
    if set(data.keys()) - allowed or any(not isinstance(v, bool) for v in data.values()):
        raise HTTPException(400, "Provide boolean values for supported notification preferences")
    pref = db.query(NotificationPreference).filter(NotificationPreference.user_id == user.id).first()
    if not pref:
        pref = NotificationPreference(user_id=user.id); db.add(pref)
    for key, value in data.items(): setattr(pref, key, value)
    db.commit(); db.refresh(pref)
    return {"budget_alerts": pref.budget_alerts, "savings_reminders": pref.savings_reminders, "monthly_summary": pref.monthly_summary}
