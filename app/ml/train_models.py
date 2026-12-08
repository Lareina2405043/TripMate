cat << 'EOF' > app/ml/train_models.py
import os
import joblib
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.naive_bayes import MultinomialNB
from sklearn.pipeline import make_pipeline
from sklearn.ensemble import RandomForestRegressor

MODEL_DIR = os.path.dirname(os.path.abspath(__file__))

# 1. Training dataset for Expense Auto-Categoriser (TF-IDF + Naive Bayes)
EXPENSE_SAMPLES = [
    # Food
    ("Breakfast at cafe", "Food"), ("Lunch thali", "Food"), ("Dinner at beach shack", "Food"),
    ("Zomato food order", "Food"), ("Swiggy biryani", "Food"), ("Coffee and snacks", "Food"),
    ("Ice cream and juice", "Food"), ("Restaurant bill", "Food"), ("Street food chaat", "Food"),
    ("Pizza and drinks", "Food"), ("Water bottles and chips", "Food"), ("Seafood dinner", "Food"),
    # Transport
    ("Uber to airport", "Transport"), ("Ola cab ride", "Transport"), ("Auto rickshaw fare", "Transport"),
    ("Train tickets IRCTC", "Transport"), ("Flight booking", "Transport"), ("Scooty rental", "Transport"),
    ("Petrol refill", "Transport"), ("Bus ticket", "Transport"), ("Metro card recharge", "Transport"),
    ("Ferry boat ticket", "Transport"), ("Toll tax and parking", "Transport"), ("Taxi to station", "Transport"),
    # Accommodation
    ("Hotel room booking", "Accommodation"), ("Zostel hostel bed", "Accommodation"),
    ("Airbnb villa stay", "Accommodation"), ("Resort night charge", "Accommodation"),
    ("Homestay booking", "Accommodation"), ("Extra mattress hotel", "Accommodation"),
    ("Guest house room", "Accommodation"), ("Early check-in fee", "Accommodation"),
    # Activities
    ("Scuba diving session", "Activities"), ("Museum entry ticket", "Activities"),
    ("Fort entry fee", "Activities"), ("Parasailing adventure", "Activities"),
    ("Trekking guide fee", "Activities"), ("Safari jeep tour", "Activities"),
    ("Boat cruise sunset", "Activities"), ("Amusement park pass", "Activities"),
    # Shopping
    ("Souvenir magnets", "Shopping"), ("Handicraft market", "Shopping"),
    ("Beachwear clothes", "Shopping"), ("Spices and tea packet", "Shopping"),
    ("Sunglasses and hat", "Shopping"), ("Local gift items", "Shopping"),
    # Miscellaneous
    ("First aid medicine", "Miscellaneous"), ("Sunscreen lotion", "Miscellaneous"),
    ("SIM card data pack", "Miscellaneous"), ("Luggage locker fee", "Miscellaneous"),
    ("Laundry service", "Miscellaneous"), ("Tip for staff", "Miscellaneous"),
]

# Category allocation ratios used to break down predicted total budget
CATEGORY_RATIOS = {
    "Accommodation": 0.35,
    "Food": 0.25,
    "Transport": 0.20,
    "Activities": 0.12,
    "Shopping": 0.05,
    "Miscellaneous": 0.03,
}

def train_and_save():
    # Train Expense Categoriser
    texts = [t for t, _ in EXPENSE_SAMPLES]
    labels = [c for _, c in EXPENSE_SAMPLES]
    categorizer = make_pipeline(TfidfVectorizer(ngram_range=(1, 2), lowercase=True), MultinomialNB())
    categorizer.fit(texts, labels)
    joblib.dump(categorizer, os.path.join(MODEL_DIR, "categorizer.joblib"))

    # Train Budget Predictor (Features: [dest_tier (1=domestic, 2=metro/hill, 3=international), days, travellers, style (1=budget, 2=standard, 3=luxury)])
    rng = np.random.default_rng(42)
    X, y = [], []
    base_per_person_day = {1: 1800, 2: 2800, 3: 6500}
    style_mult = {1: 0.75, 2: 1.0, 3: 1.65}

    for _ in range(300):
        tier = int(rng.choice([1, 2, 3]))
        days = int(rng.integers(1, 15))
        travellers = int(rng.integers(1, 10))
        style = int(rng.choice([1, 2, 3]))
        noise = rng.normal(0, 400)
        total_cost = max(1000.0, base_per_person_day[tier] * days * travellers * style_mult[style] + noise)
        X.append([tier, days, travellers, style])
        y.append(total_cost)

    regressor = RandomForestRegressor(n_estimators=100, random_state=42)
    regressor.fit(np.array(X), np.array(y))
    joblib.dump({"model": regressor, "ratios": CATEGORY_RATIOS}, os.path.join(MODEL_DIR, "budget_predictor.joblib"))
    print("Saved categorizer.joblib and budget_predictor.joblib successfully!")

if __name__ == "__main__":
    train_and_save()
EOF
