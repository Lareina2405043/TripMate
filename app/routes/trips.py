from datetime import datetime
from flask import Blueprint, render_template, request, redirect, url_for, flash
from flask_login import login_required, current_user
from app import db
from app.models import Trip, TripMember, User

trips_bp = Blueprint("trips", __name__)

def _user_membership(trip_id, user_id):
    return TripMember.query.filter_by(trip_id=trip_id, user_id=user_id).first()

@trips_bp.route("/dashboard")
@login_required
def dashboard():
    memberships = TripMember.query.filter_by(user_id=current_user.user_id).all()
    trip_ids = [m.trip_id for m in memberships]
    trips = Trip.query.filter(Trip.trip_id.in_(trip_ids)).order_by(Trip.start_date.desc()).all() if trip_ids else []
    return render_template("trips/dashboard.html", trips=trips)

@trips_bp.route("/trips/create", methods=["GET", "POST"])
@login_required
def create_trip():
    if request.method == "POST":
        title = request.form.get("title", "").strip()
        destination = request.form.get("destination", "").strip()
        start_str = request.form.get("start_date")
        end_str = request.form.get("end_date")
        total_budget = request.form.get("total_budget") or 0

        try:
            start_date = datetime.strptime(start_str, "%Y-%m-%d").date()
            end_date = datetime.strptime(end_str, "%Y-%m-%d").date()
        except (ValueError, TypeError):
            flash("Please provide valid start and end dates.", "danger")
            return redirect(url_for("trips.create_trip"))

        if end_date < start_date:
            flash("End date cannot be earlier than start date.", "danger")
            return redirect(url_for("trips.create_trip"))

        trip = Trip(
            owner_id=current_user.user_id,
            title=title,
            destination=destination,
            start_date=start_date,
            end_date=end_date,
            total_budget=total_budget,
            status="planned"
        )
        db.session.add(trip)
        db.session.flush()  # Generates trip.trip_id before commit

        owner_member = TripMember(
            trip_id=trip.trip_id,
            user_id=current_user.user_id,
            role="owner"
        )
        db.session.add(owner_member)
        db.session.commit()

        flash("Trip created successfully!", "success")
        return redirect(url_for("trips.trip_detail", trip_id=trip.trip_id))

    return render_template("trips/create_trip.html")

@trips_bp.route("/trips/<int:trip_id>")
@login_required
def trip_detail(trip_id):
    membership = _user_membership(trip_id, current_user.user_id)
    if not membership:
        flash("You do not have access to this trip.", "danger")
        return redirect(url_for("trips.dashboard"))

    trip = db.session.get(Trip, trip_id)
    members_query = (
        db.session.query(User, TripMember)
        .join(TripMember, User.user_id == TripMember.user_id)
        .filter(TripMember.trip_id == trip_id)
        .all()
    )
    return render_template(
        "trips/trip_detail.html",
        trip=trip,
        members=members_query,
        is_owner=(membership.role == "owner")
    )

@trips_bp.route("/trips/<int:trip_id>/edit", methods=["GET", "POST"])
@login_required
def edit_trip(trip_id):
    trip = db.session.get(Trip, trip_id)
    if not trip or trip.owner_id != current_user.user_id:
        flash("Only the trip owner can edit this trip.", "danger")
        return redirect(url_for("trips.dashboard"))

    if request.method == "POST":
        trip.title = request.form.get("title", trip.title).strip()
        trip.destination = request.form.get("destination", trip.destination).strip()
        trip.start_date = datetime.strptime(request.form.get("start_date"), "%Y-%m-%d").date()
        trip.end_date = datetime.strptime(request.form.get("end_date"), "%Y-%m-%d").date()
        trip.total_budget = request.form.get("total_budget") or 0
        trip.status = request.form.get("status", trip.status)
        db.session.commit()
        flash("Trip updated!", "success")
        return redirect(url_for("trips.trip_detail", trip_id=trip.trip_id))

    return render_template("trips/edit_trip.html", trip=trip)

@trips_bp.route("/trips/<int:trip_id>/delete", methods=["POST"])
@login_required
def delete_trip(trip_id):
    trip = db.session.get(Trip, trip_id)
    if not trip or trip.owner_id != current_user.user_id:
        flash("Only the trip owner can delete this trip.", "danger")
        return redirect(url_for("trips.dashboard"))

    TripMember.query.filter_by(trip_id=trip_id).delete()
    db.session.delete(trip)
    db.session.commit()
    flash("Trip deleted.", "info")
    return redirect(url_for("trips.dashboard"))

@trips_bp.route("/trips/<int:trip_id>/invite", methods=["POST"])
@login_required
def invite_member(trip_id):
    trip = db.session.get(Trip, trip_id)
    if not trip or trip.owner_id != current_user.user_id:
        flash("Only the trip owner can invite members.", "danger")
        return redirect(url_for("trips.trip_detail", trip_id=trip_id))

    email = request.form.get("email", "").strip().lower()
    invited_user = User.query.filter_by(email=email).first()

    if not invited_user:
        flash("No registered user found with that email. Ask them to sign up first.", "warning")
        return redirect(url_for("trips.trip_detail", trip_id=trip_id))

    if _user_membership(trip_id, invited_user.user_id):
        flash(f"{invited_user.name} is already on this trip.", "info")
        return redirect(url_for("trips.trip_detail", trip_id=trip_id))

    db.session.add(TripMember(trip_id=trip_id, user_id=invited_user.user_id, role="member"))
    db.session.commit()
    flash(f"Added {invited_user.name} to the trip!", "success")
    return redirect(url_for("trips.trip_detail", trip_id=trip_id))
