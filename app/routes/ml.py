import os
import joblib
import numpy as np
from flask import Blueprint, request, jsonify, render_template, redirect, url_for, flash
from flask_login import login_required, current_user
from app.models import Category, Trip, TripMember

ml_bp = Blueprint("ml", __name__)
MODEL_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "ml")

def _load_models():
    cat_path = os.path.join(MODEL_DIR, "categorizer.joblib")
    bud_path = os.path.join(MODEL_DIR, "budget_predictor.joblib")
    if not os.path.exists(cat_path) or not os.path.exists(bud_path):
        from app.ml.train_models import train_and_save
        train_and_save()
    return joblib.load(cat_path), joblib.load(bud_path)

@ml_bp.route("/api/ml/categorize", methods=["POST"])
@login_required
def predict_category():
    data = request.get_json(silent=True) or {}
    description = data.get("description", "").strip()
    if not description:
        return jsonify({"category_id": None, "category_name": None})

    categorizer, _ = _load_models()
    predicted_name = categorizer.predict([description])[0]
    cat = Category.query.filter_by(name=predicted_name).first()
    return jsonify({
        "category_id": cat.category_id if cat else None,
        "category_name": predicted_name,
    })

@ml_bp.route("/ml/budget-predictor", methods=["GET", "POST"])
@login_required
def budget_predictor():
    prediction = None
    if request.method == "POST":
        tier = int(request.form.get("dest_tier", 1))
        days = max(1, int(request.form.get("days", 3)))
        travellers = max(1, int(request.form.get("travellers", 2)))
        style = int(request.form.get("style", 2))

        _, bud_bundle = _load_models()
        model = bud_bundle["model"]
        ratios = bud_bundle["ratios"]

        est_total = float(model.predict(np.array([[tier, days, travellers, style]]))[0])
        breakdown = {cat: round(est_total * r, 2) for cat, r in ratios.items()}
        prediction = {
            "total": round(est_total, 2),
            "low": round(est_total * 0.9, 2),
            "high": round(est_total * 1.1, 2),
            "breakdown": breakdown,
            "days": days,
            "travellers": travellers,
        }

    return render_template("ml/budget_predictor.html", prediction=prediction)
