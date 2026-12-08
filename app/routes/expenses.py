from datetime import datetime
from decimal import Decimal
from flask import Blueprint, render_template, request, redirect, url_for, flash
from flask_login import login_required, current_user
from sqlalchemy import func
from app import db
from app.models import Trip, TripMember, User, Category, Expense, ExpenseSplit
from app.routes.budgets import get_budget_status
from app.utils.splitting import calculate_expense_splits

expenses_bp = Blueprint("expenses", __name__)

def _get_authorized_trip(trip_id):
    membership = TripMember.query.filter_by(trip_id=trip_id, user_id=current_user.user_id).first()
    if not membership:
        return None
    return db.session.get(Trip, trip_id)

def compute_member_balances(trip_id):
    """Returns list of dicts with paid, owed, and net balance (paid - owed) per member."""
    members = (
        db.session.query(User)
        .join(TripMember, User.user_id == TripMember.user_id)
        .filter(TripMember.trip_id == trip_id)
        .all()
    )
    paid_rows = (
        db.session.query(Expense.paid_by, func.coalesce(func.sum(Expense.amount), 0))
        .filter(Expense.trip_id == trip_id)
        .group_by(Expense.paid_by)
        .all()
    )
    owed_rows = (
        db.session.query(ExpenseSplit.user_id, func.coalesce(func.sum(ExpenseSplit.share_amount), 0))
        .join(Expense, Expense.expense_id == ExpenseSplit.expense_id)
        .filter(Expense.trip_id == trip_id)
        .group_by(ExpenseSplit.user_id)
        .all()
    )

    paid_map = {uid: Decimal(str(amt)) for uid, amt in paid_rows}
    owed_map = {uid: Decimal(str(amt)) for uid, amt in owed_rows}

    balances = []
    for u in members:
        paid = paid_map.get(u.user_id, Decimal("0.00"))
        owed = owed_map.get(u.user_id, Decimal("0.00"))
        balances.append({
            "user": u,
            "paid": paid,
            "owed": owed,
            "net": paid - owed,
        })
    return balances

@expenses_bp.route("/trips/<int:trip_id>/expenses", methods=["GET", "POST"])
@login_required
def manage_expenses(trip_id):
    trip = _get_authorized_trip(trip_id)
    if not trip:
        flash("Access denied.", "danger")
        return redirect(url_for("trips.dashboard"))

    members = (
        db.session.query(User)
        .join(TripMember, User.user_id == TripMember.user_id)
        .filter(TripMember.trip_id == trip_id)
        .all()
    )
    categories = Category.query.order_by(Category.category_id.asc()).all()

    if request.method == "POST":
        try:
            amount = Decimal(str(request.form.get("amount", "0")))
            category_id = int(request.form.get("category_id"))
            paid_by = int(request.form.get("paid_by"))
            expense_date = datetime.strptime(request.form.get("expense_date"), "%Y-%m-%d").date()
            split_type = request.form.get("split_type", "equal")

            selected_ids = request.form.getlist("include_user")
            member_inputs = []
            for uid_str in selected_ids:
                val = request.form.get(f"split_val_{uid_str}", "").strip()
                member_inputs.append({"user_id": int(uid_str), "value": val if val else 0})

            splits_map = calculate_expense_splits(amount, split_type, member_inputs)

            expense = Expense(
                trip_id=trip_id,
                category_id=category_id,
                paid_by=paid_by,
                amount=amount,
                expense_date=expense_date,
            )
            db.session.add(expense)
            db.session.flush()

            for uid, share in splits_map.items():
                if share > 0:
                    db.session.add(ExpenseSplit(
                        expense_id=expense.expense_id,
                        user_id=uid,
                        share_amount=share,
                    ))

            db.session.commit()
            flash("Expense recorded and split!", "success")

            # Trigger Week 5 budget threshold alerts immediately
            budget_status = get_budget_status(trip_id)
            for level, msg in budget_status["alerts"]:
                flash(msg, level)

        except ValueError as err:
            db.session.rollback()
            flash(str(err), "danger")

        return redirect(url_for("expenses.manage_expenses", trip_id=trip_id))

    expense_rows = (
        db.session.query(Expense, Category, User)
        .join(Category, Expense.category_id == Category.category_id)
        .join(User, Expense.paid_by == User.user_id)
        .filter(Expense.trip_id == trip_id)
        .order_by(Expense.expense_date.desc(), Expense.expense_id.desc())
        .all()
    )

    splits_by_expense = {}
    all_splits = (
        db.session.query(ExpenseSplit, User)
        .join(User, ExpenseSplit.user_id == User.user_id)
        .join(Expense, Expense.expense_id == ExpenseSplit.expense_id)
        .filter(Expense.trip_id == trip_id)
        .all()
    )
    for sp, usr in all_splits:
        splits_by_expense.setdefault(sp.expense_id, []).append((usr.name, sp.share_amount))

    balances = compute_member_balances(trip_id)
    return render_template(
        "expenses/tracker.html",
        trip=trip,
        members=members,
        categories=categories,
        expense_rows=expense_rows,
        splits_by_expense=splits_by_expense,
        balances=balances,
    )

@expenses_bp.route("/trips/<int:trip_id>/expenses/<int:expense_id>/delete", methods=["POST"])
@login_required
def delete_expense(trip_id, expense_id):
    trip = _get_authorized_trip(trip_id)
    expense = db.session.get(Expense, expense_id)
    if trip and expense and expense.trip_id == trip_id:
        ExpenseSplit.query.filter_by(expense_id=expense_id).delete()
        db.session.delete(expense)
        db.session.commit()
        flash("Expense deleted.", "info")
    return redirect(url_for("expenses.manage_expenses", trip_id=trip_id))
