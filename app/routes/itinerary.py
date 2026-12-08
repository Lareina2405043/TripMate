from datetime import datetime
from flask import Blueprint, render_template, request, redirect, url_for, flash
from flask_login import login_required, current_user
from app import db
from app.models import Trip, TripMember, ItineraryItem

itinerary_bp = Blueprint("itinerary", __name__)

def _get_authorized_trip(trip_id):
    membership = TripMember.query.filter_by(trip_id=trip_id, user_id=current_user.user_id).first()
    if not membership:
        return None
    return db.session.get(Trip, trip_id)

@itinerary_bp.route("/trips/<int:trip_id>/itinerary", methods=["GET", "POST"])
@login_required
def view_itinerary(trip_id):
    trip = _get_authorized_trip(trip_id)
    if not trip:
        flash("Access denied.", "danger")
        return redirect(url_for("trips.dashboard"))

    total_days = max(1, (trip.end_date - trip.start_date).days + 1)

    if request.method == "POST":
        day_no = int(request.form.get("day_no", 1))
        time_str = request.form.get("time", "").strip()
        title = request.form.get("title", "").strip()
        place = request.form.get("place", "").strip()

        parsed_time = None
        if time_str:
            parsed_time = datetime.strptime(time_str, "%H:%M").time()
            # Overlap detection: warn if another activity already exists at the exact same day & time
            conflict = ItineraryItem.query.filter_by(
                trip_id=trip_id, day_no=day_no, time=parsed_time
            ).first()
            if conflict:
                flash(f"Time overlap warning: '{conflict.title}' is already scheduled on Day {day_no} at {time_str}.", "warning")

        item = ItineraryItem(
            trip_id=trip_id,
            day_no=day_no,
            time=parsed_time,
            title=title,
            place=place
        )
        db.session.add(item)
        db.session.commit()
        flash("Activity added to itinerary!", "success")
        return redirect(url_for("itinerary.view_itinerary", trip_id=trip_id))

    items = (
        ItineraryItem.query
        .filter_by(trip_id=trip_id)
        .order_by(ItineraryItem.day_no.asc(), ItineraryItem.time.asc().nullslast(), ItineraryItem.item_id.asc())
        .all()
    )

    days_map = {d: [] for d in range(1, total_days + 1)}
    for item in items:
        days_map.setdefault(item.day_no, []).append(item)

    return render_template("itinerary/plan.html", trip=trip, days_map=days_map, total_days=total_days, items=items)

@itinerary_bp.route("/trips/<int:trip_id>/itinerary/<int:item_id>/move", methods=["POST"])
@login_required
def move_item(trip_id, item_id):
    trip = _get_authorized_trip(trip_id)
    item = db.session.get(ItineraryItem, item_id)
    if not trip or not item or item.trip_id != trip_id:
        flash("Item not found.", "danger")
        return redirect(url_for("trips.dashboard"))

    new_day = int(request.form.get("day_no", item.day_no))
    new_time_str = request.form.get("time", "").strip()
    item.day_no = new_day
    item.time = datetime.strptime(new_time_str, "%H:%M").time() if new_time_str else None
    db.session.commit()
    flash("Activity updated/reordered.", "success")
    return redirect(url_for("itinerary.view_itinerary", trip_id=trip_id))

@itinerary_bp.route("/trips/<int:trip_id>/itinerary/<int:item_id>/delete", methods=["POST"])
@login_required
def delete_item(trip_id, item_id):
    trip = _get_authorized_trip(trip_id)
    item = db.session.get(ItineraryItem, item_id)
    if trip and item and item.trip_id == trip_id:
        db.session.delete(item)
        db.session.commit()
        flash("Activity removed.", "info")
    return redirect(url_for("itinerary.view_itinerary", trip_id=trip_id))
