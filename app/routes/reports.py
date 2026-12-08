import csv
import io
from decimal import Decimal
from flask import Blueprint, render_template, Response, flash, redirect, url_for
from flask_login import login_required, current_user
from sqlalchemy import func
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
from reportlab.lib.styles import getSampleStyleSheet
from app import db
from app.models import Trip, TripMember, User, Category, Expense, ItineraryItem, Settlement
from app.routes.settlements import get_adjusted_balances
from app.utils.splitting import simplify_debts

reports_bp = Blueprint("reports", __name__)

def _get_authorized_trip(trip_id):
    membership = TripMember.query.filter_by(trip_id=trip_id, user_id=current_user.user_id).first()
    if not membership:
        return None
    return db.session.get(Trip, trip_id)

@reports_bp.route("/trips/<int:trip_id>/reports")
@login_required
def trip_reports(trip_id):
    trip = _get_authorized_trip(trip_id)
    if not trip:
        flash("Access denied.", "danger")
        return redirect(url_for("trips.dashboard"))

    # 1. Category-wise spending
    cat_rows = (
        db.session.query(Category.name, func.coalesce(func.sum(Expense.amount), 0))
        .join(Expense, Expense.category_id == Category.category_id)
        .filter(Expense.trip_id == trip_id)
        .group_by(Category.name)
        .all()
    )
    cat_labels = [r[0] for r in cat_rows]
    cat_values = [float(r[1]) for r in cat_rows]

    # 2. Daily spending trend
    daily_rows = (
        db.session.query(Expense.expense_date, func.coalesce(func.sum(Expense.amount), 0))
        .filter(Expense.trip_id == trip_id)
        .group_by(Expense.expense_date)
        .order_by(Expense.expense_date.asc())
        .all()
    )
    daily_labels = [str(r[0]) for r in daily_rows]
    daily_values = [float(r[1]) for r in daily_rows]

    # 3. Per-member summary
    balances = get_adjusted_balances(trip_id)
    total_spent = sum((Decimal(str(v)) for v in cat_values), Decimal("0.00"))

    return render_template(
        "reports/dashboard.html",
        trip=trip,
        cat_labels=cat_labels,
        cat_values=cat_values,
        daily_labels=daily_labels,
        daily_values=daily_values,
        balances=balances,
        total_spent=total_spent,
    )

@reports_bp.route("/trips/<int:trip_id>/reports/export.csv")
@login_required
def export_csv(trip_id):
    trip = _get_authorized_trip(trip_id)
    if not trip:
        flash("Access denied.", "danger")
        return redirect(url_for("trips.dashboard"))

    rows = (
        db.session.query(Expense, Category, User)
        .join(Category, Expense.category_id == Category.category_id)
        .join(User, Expense.paid_by == User.user_id)
        .filter(Expense.trip_id == trip_id)
        .order_by(Expense.expense_date.asc())
        .all()
    )

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["Expense ID", "Date", "Category", "Paid By", f"Amount ({current_user.home_currency})"])
    for exp, cat, payer in rows:
        writer.writerow([exp.expense_id, exp.expense_date, cat.name, payer.name, f"{exp.amount:.2f}"])

    filename = f"TripMate_{trip.title.replace(' ', '_')}_Expenses.csv"
    return Response(
        output.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )

@reports_bp.route("/trips/<int:trip_id>/reports/export.pdf")
@login_required
def export_pdf(trip_id):
    trip = _get_authorized_trip(trip_id)
    if not trip:
        flash("Access denied.", "danger")
        return redirect(url_for("trips.dashboard"))

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4)
    styles = getSampleStyleSheet()
    elements = []

    # Header
    elements.append(Paragraph(f"TripMate Dossier: {trip.title}", styles["Title"]))
    elements.append(Paragraph(f"Destination: {trip.destination} | Dates: {trip.start_date} to {trip.end_date}", styles["Normal"]))
    elements.append(Paragraph(f"Total Budget: {current_user.home_currency} {trip.total_budget}", styles["Normal"]))
    elements.append(Spacer(1, 14))

    # Section 1: Itinerary
    elements.append(Paragraph("1. Day-Wise Itinerary", styles["Heading2"]))
    itin_items = ItineraryItem.query.filter_by(trip_id=trip_id).order_by(ItineraryItem.day_no.asc(), ItineraryItem.time.asc()).all()
    if itin_items:
        itin_data = [["Day", "Time", "Activity", "Place"]]
        for it in itin_items:
            itin_data.append([f"Day {it.day_no}", it.time.strftime("%H:%M") if it.time else "-", it.title, it.place or "-"])
        t = Table(itin_data, colWidths=[55, 60, 200, 150])
        t.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#d81b8a")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ]))
        elements.append(t)
    else:
        elements.append(Paragraph("No itinerary items recorded.", styles["Normal"]))
    elements.append(Spacer(1, 14))

    # Section 2: Expense Ledger
    elements.append(Paragraph("2. Expense Summary", styles["Heading2"]))
    exp_rows = (
        db.session.query(Expense, Category, User)
        .join(Category, Expense.category_id == Category.category_id)
        .join(User, Expense.paid_by == User.user_id)
        .filter(Expense.trip_id == trip_id)
        .order_by(Expense.expense_date.asc())
        .all()
    )
    if exp_rows:
        exp_data = [["Date", "Category", "Paid By", f"Amount ({current_user.home_currency})"]]
        for exp, cat, payer in exp_rows:
            exp_data.append([str(exp.expense_date), cat.name, payer.name, f"{exp.amount:.2f}"])
        t2 = Table(exp_data, colWidths=[90, 120, 140, 115])
        t2.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#d81b8a")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ]))
        elements.append(t2)
    else:
        elements.append(Paragraph("No expenses recorded.", styles["Normal"]))
    elements.append(Spacer(1, 14))

    # Section 3: Pending Settle-Up Transfers
    elements.append(Paragraph("3. Settle-Up Summary", styles["Heading2"]))
    balances = get_adjusted_balances(trip_id)
    transfers = simplify_debts(balances)
    if transfers:
        for tr in transfers:
            elements.append(Paragraph(
                f"• {tr['from_user'].name} pays {tr['to_user'].name}: {current_user.home_currency} {tr['amount']:.2f}",
                styles["Normal"],
            ))
    else:
        elements.append(Paragraph("All balances settled!", styles["Normal"]))

    doc.build(elements)
    buffer.seek(0)
    filename = f"TripMate_{trip.title.replace(' ', '_')}_Dossier.pdf"
    return Response(
        buffer.getvalue(),
        mimetype="application/pdf",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )
