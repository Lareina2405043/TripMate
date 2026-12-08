from datetime import date
from decimal import Decimal
from urllib.parse import quote
from flask import Blueprint, render_template, request, redirect, url_for, flash
from flask_login import login_required, current_user
from sqlalchemy import func
from app import db
from app.models import Trip, TripMember, User, Settlement
from app.routes.expenses import compute_member_balances
from app.utils.splitting import simplify_debts

settlements_bp = Blueprint("settlements", __name__)

def _get_authorized_trip(trip_id):
    membership = TripMember.query.filter_by(trip_id=trip_id, user_id=current_user.user_id).first()
    if not membership:
        return None
    return db.session.get(Trip, trip_id)

def get_adjusted_balances(trip_id):
    """Adjusts expense net balances by already-confirmed settlements."""
    balances = compute_member_balances(trip_id)
    settled_rows = Settlement.query.filter_by(trip_id=trip_id, status="settled").all()

    adjustment = {}
    for s in settled_rows:
        amt = Decimal(str(s.amount))
        adjustment[s.from_user] = adjustment.get(s.from_user, Decimal("0.00")) + amt
        adjustment[s.to_user] = adjustment.get(s.to_user, Decimal("0.00")) - amt

    for b in balances:
        uid = b["user"].user_id
        b["net"] = b["net"] + adjustment.get(uid, Decimal("0.00"))
    return balances

@settlements_bp.route("/trips/<int:trip_id>/settle")
@login_required
def settle_up(trip_id):
    trip = _get_authorized_trip(trip_id)
    if not trip:
        flash("Access denied.", "danger")
        return redirect(url_for("trips.dashboard"))

    balances = get_adjusted_balances(trip_id)
    suggested_transfers = simplify_debts(balances)

    # Attach UPI deep links (demo VPA format) for INR trips
    for t in suggested_transfers:
        payee_name = quote(t["to_user"].name)
        note = quote(f"TripMate {trip.title}")
        t["upi_link"] = f"upi://pay?pa=tripmate@upi&pn={payee_name}&am={t['amount']:.2f}&cu=INR&tn={note}"

    history = (
        db.session.query(Settlement)
        .filter_by(trip_id=trip_id)
        .order_by(Settlement.settlement_id.desc())
        .all()
    )
    users_map = {u.user_id: u.name for u in User.query.all()}

    return render_template(
        "settlements/settle.html",
        trip=trip,
        balances=balances,
        transfers=suggested_transfers,
        history=history,
        users_map=users_map,
    )

@settlements_bp.route("/trips/<int:trip_id>/settle/record", methods=["POST"])
@login_required
def record_settlement(trip_id):
    trip = _get_authorized_trip(trip_id)
    if not trip:
        flash("Access denied.", "danger")
        return redirect(url_for("trips.dashboard"))

    from_user = int(request.form.get("from_user"))
    to_user = int(request.form.get("to_user"))
    amount = Decimal(str(request.form.get("amount", "0")))

    if amount <= 0:
        flash("Invalid settlement amount.", "danger")
        return redirect(url_for("settlements.settle_up", trip_id=trip_id))

    # If recipient marks it directly, confirm immediately; otherwise mark pending for recipient confirmation
    status = "settled" if current_user.user_id == to_user else "pending"
    settled_on = date.today() if status == "settled" else None

    s = Settlement(
        trip_id=trip_id,
        from_user=from_user,
        to_user=to_user,
        amount=amount,
        status=status,
        settled_on=settled_on,
    )
    db.session.add(s)
    db.session.commit()

    if status == "settled":
        flash("Settlement recorded and confirmed!", "success")
    else:
        flash("Payment logged! Waiting for recipient confirmation.", "info")
    return redirect(url_for("settlements.settle_up", trip_id=trip_id))

@settlements_bp.route("/trips/<int:trip_id>/settle/<int:settlement_id>/confirm", methods=["POST"])
@login_required
def confirm_settlement(trip_id, settlement_id):
    s = db.session.get(Settlement, settlement_id)
    if not s or s.trip_id != trip_id or s.to_user != current_user.user_id:
        flash("Only the recipient can confirm this payment.", "danger")
        return redirect(url_for("settlements.settle_up", trip_id=trip_id))

    s.status = "settled"
    s.settled_on = date.today()
    db.session.commit()
    flash("Payment confirmed! Balances updated.", "success")
    return redirect(url_for("settlements.settle_up", trip_id=trip_id))
