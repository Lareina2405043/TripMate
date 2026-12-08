from decimal import Decimal
from flask import Blueprint, render_template, request, redirect, url_for, flash
from flask_login import login_required, current_user
from sqlalchemy import func
from app import db
from app.models import Trip, TripMember, Category, Budget, Expense

budgets_bp = Blueprint("budgets", __name__)

def _get_authorized_trip(trip_id):
    membership = TripMember.query.filter_by(trip_id=trip_id, user_id=current_user.user_id).first()
    if not membership:
        return None, None
    return db.session.get(Trip, trip_id), membership

def get_budget_status(trip_id):
    """Returns total & per-category spend stats and 80%/100% alert lists."""
    trip = db.session.get(Trip, trip_id)
    categories = Category.query.order_by(Category.category_id.asc()).all()
    budgets = {b.category_id: b for b in Budget.query.filter_by(trip_id=trip_id).all()}

    spent_rows = (
        db.session.query(Expense.category_id, func.coalesce(func.sum(Expense.amount), 0))
        .filter(Expense.trip_id == trip_id)
        .group_by(Expense.category_id)
        .all()
    )
    spent_map = {cat_id: Decimal(str(total)) for cat_id, total in spent_rows}

    total_spent = sum(spent_map.values(), Decimal("0.00"))
    total_limit = Decimal(str(trip.total_budget or 0))
    total_pct = float((total_spent / total_limit) * 100) if total_limit > 0 else 0.0

    alerts = []
    if total_limit > 0:
        if total_pct >= 100:
            alerts.append(("danger", f"Total trip budget exceeded! Spent {total_spent:.2f} of {total_limit:.2f} ({total_pct:.0f}%)."))
        elif total_pct >= 80:
            alerts.append(("warning", f"Total trip budget warning: You have used {total_pct:.0f}% ({total_spent:.2f} / {total_limit:.2f})."))

    category_rows = []
    for cat in categories:
        b = budgets.get(cat.category_id)
        limit_amt = Decimal(str(b.limit_amount)) if b else Decimal("0.00")
        spent_amt = spent_map.get(cat.category_id, Decimal("0.00"))
        remaining = limit_amt - spent_amt
        pct = float((spent_amt / limit_amt) * 100) if limit_amt > 0 else 0.0

        if limit_amt > 0:
            if pct >= 100:
                alerts.append(("danger", f"{cat.name} budget exceeded ({pct:.0f}%): {spent_amt:.2f} / {limit_amt:.2f}."))
            elif pct >= 80:
                alerts.append(("warning", f"{cat.name} budget at {pct:.0f}% ({spent_amt:.2f} / {limit_amt:.2f})."))

        category_rows.append({
            "category": cat,
            "budget_id": b.budget_id if b else None,
            "limit": limit_amt,
            "spent": spent_amt,
            "remaining": remaining,
            "pct": min(pct, 100.0),
            "raw_pct": pct,
        })

    return {
        "total_limit": total_limit,
        "total_spent": total_spent,
        "total_remaining": total_limit - total_spent,
        "total_pct": min(total_pct, 100.0),
        "raw_total_pct": total_pct,
        "category_rows": category_rows,
        "alerts": alerts,
    }

@budgets_bp.route("/trips/<int:trip_id>/budget", methods=["GET", "POST"])
@login_required
def manage_budget(trip_id):
    trip, membership = _get_authorized_trip(trip_id)
    if not trip:
        flash("Access denied.", "danger")
        return redirect(url_for("trips.dashboard"))

    if request.method == "POST":
        if membership.role != "owner":
            flash("Only the trip owner can update budget limits.", "danger")
            return redirect(url_for("budgets.manage_budget", trip_id=trip_id))

        new_total = request.form.get("total_budget")
        if new_total is not None and new_total != "":
            trip.total_budget = Decimal(str(new_total))

        categories = Category.query.all()
        for cat in categories:
            field_val = request.form.get(f"cat_{cat.category_id}", "").strip()
            existing = Budget.query.filter_by(trip_id=trip_id, category_id=cat.category_id).first()
            if field_val != "":
                amt = Decimal(str(field_val))
                if existing:
                    existing.limit_amount = amt
                elif amt > 0:
                    db.session.add(Budget(trip_id=trip_id, category_id=cat.category_id, limit_amount=amt))

        db.session.commit()
        flash("Trip and category budgets saved!", "success")
        return redirect(url_for("budgets.manage_budget", trip_id=trip_id))

    status = get_budget_status(trip_id)
    return render_template(
        "budgets/manage.html",
        trip=trip,
        status=status,
        is_owner=(membership.role == "owner"),
    )
