def monthly_summary(db, user_id, month):
    from app.models.models import Transaction, Budget
    rows = [r for r in db.query(Transaction).filter(Transaction.user_id == user_id).all() if r.transaction_date and r.transaction_date.isoformat().startswith(month)]
    income = sum(r.amount for r in rows if r.kind == "income")
    expenses = sum(r.amount for r in rows if r.kind == "expense")
    categories = {}
    for r in rows:
        if r.kind == "expense": categories[r.category] = categories.get(r.category, 0) + r.amount
    budgets = db.query(Budget).filter(Budget.user_id == user_id, Budget.month == month).all()
    return {"month": month, "income": income, "expenses": expenses, "available": income-expenses,
            "savings_rate": round((income-expenses)/income*100, 1) if income else None,
            "expense_breakdown": [{"category": k, "amount": v} for k,v in categories.items()],
            "budgets": [{"category": b.category, "budget": b.amount, "spent": categories.get(b.category, 0)} for b in budgets]}
