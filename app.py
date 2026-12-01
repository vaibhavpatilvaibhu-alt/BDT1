import os, io, csv, json
from datetime import datetime
from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify, send_file
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from sqlalchemy import func
from database.models import db, User, Dataset, TransportRecord, AnalysisRun
from data_processor import process_csv

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
UPLOAD_DIR = os.path.join(BASE_DIR, "uploads")
os.makedirs(UPLOAD_DIR, exist_ok=True)

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "change-this-development-key")
app.config["SQLALCHEMY_DATABASE_URI"] = os.environ.get("DATABASE_URL", "sqlite:///" + os.path.join(BASE_DIR, "transitpulse.db"))
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
app.config["MAX_CONTENT_LENGTH"] = 10 * 1024 * 1024
app.config["UPLOAD_FOLDER"] = UPLOAD_DIR
db.init_app(app)

with app.app_context():
    db.create_all()
    if not User.query.filter_by(email="admin@transitpulse.local").first():
        db.session.add(User(name="Demo Admin", email="admin@transitpulse.local",
                            password_hash=generate_password_hash("ChangeMe123!"), role="admin"))
        db.session.commit()

def login_required(fn):
    @wraps(fn)
    def wrapped(*args, **kwargs):
        if not session.get("user_id"):
            return redirect(url_for("login"))
        return fn(*args, **kwargs)
    return wrapped

def admin_required(fn):
    @wraps(fn)
    def wrapped(*args, **kwargs):
        if session.get("role") != "admin":
            flash("Administrator access is required.", "warning")
            return redirect(url_for("dashboard"))
        return fn(*args, **kwargs)
    return wrapped

@app.route("/")
def index():
    return render_template("index.html")

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name, email, password = (request.form.get(k, "").strip() for k in ("name", "email", "password"))
        if not name or not email or len(password) < 8:
            flash("Enter your name, email, and a password of at least 8 characters.", "danger")
        elif User.query.filter_by(email=email.lower()).first():
            flash("An account with that email already exists.", "danger")
        else:
            user = User(name=name, email=email.lower(), password_hash=generate_password_hash(password))
            db.session.add(user); db.session.commit()
            flash("Registration successful. Please sign in.", "success")
            return redirect(url_for("login"))
    return render_template("register.html")

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        user = User.query.filter_by(email=email).first()
        if user and check_password_hash(user.password_hash, request.form.get("password", "")):
            session.clear()
            session.update(user_id=user.id, user_name=user.name, role=user.role)
            return redirect(url_for("dashboard"))
        flash("Invalid email or password.", "danger")
    return render_template("login.html")

@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("index"))

@app.route("/dashboard")
@login_required
def dashboard():
    uid = session["user_id"]
    total_records = TransportRecord.query.join(Dataset).filter(Dataset.owner_id == uid).count()
    total_routes = db.session.query(func.count(func.distinct(TransportRecord.route_id))).join(Dataset).filter(Dataset.owner_id == uid).scalar() or 0
    total_passengers = db.session.query(func.sum(TransportRecord.passenger_count)).join(Dataset).filter(Dataset.owner_id == uid).scalar() or 0
    total_trips = db.session.query(func.sum(TransportRecord.trip_count)).join(Dataset).filter(Dataset.owner_id == uid).scalar() or 0
    latest = Dataset.query.filter_by(owner_id=uid).order_by(Dataset.created_at.desc()).limit(5).all()
    return render_template("dashboard.html", total_records=total_records, total_routes=total_routes,
                           total_passengers=int(total_passengers), total_trips=int(total_trips), latest=latest)

@app.route("/datasets")
@login_required
def datasets():
    items = Dataset.query.filter_by(owner_id=session["user_id"]).order_by(Dataset.created_at.desc()).all()
    return render_template("datasets.html", datasets=items)

@app.route("/upload-dataset", methods=["POST"])
@login_required
def upload_dataset():
    file = request.files.get("dataset")
    if not file or not file.filename:
        flash("Choose a CSV file first.", "danger"); return redirect(url_for("datasets"))
    filename = secure_filename(file.filename)
    if not filename.lower().endswith(".csv"):
        flash("Only CSV files are supported.", "danger"); return redirect(url_for("datasets"))
    path = os.path.join(app.config["UPLOAD_FOLDER"], f"{session['user_id']}_{datetime.utcnow().timestamp()}_{filename}")
    file.save(path)
    try:
        preview, records, stats = process_csv(path)
        dataset = Dataset(name=filename, owner_id=session["user_id"], record_count=len(records), status="Processed")
        db.session.add(dataset); db.session.flush()
        for row in records:
            db.session.add(TransportRecord(dataset_id=dataset.id, **row))
        db.session.add(AnalysisRun(dataset_id=dataset.id, mapper_pairs=stats["mapper_pairs"],
                                   reducer_groups=stats["reducer_groups"], duration_ms=stats["duration_ms"]))
        db.session.commit()
        flash(f"Dataset processed successfully: {len(records)} valid records.", "success")
    except Exception as exc:
        db.session.rollback()
        flash(f"Could not process CSV: {exc}", "danger")
    finally:
        try: os.remove(path)
        except OSError: pass
    return redirect(url_for("datasets"))

@app.route("/map")
@login_required
def map_view():
    return render_template("map.html")

@app.route("/analytics")
@login_required
def analytics():
    return render_template("analytics.html")

@app.route("/api/analytics")
@login_required
def api_analytics():
    uid = session["user_id"]
    rows = TransportRecord.query.join(Dataset).filter(Dataset.owner_id == uid).all()
    by_route, by_hour, by_stop = {}, {}, {}
    for r in rows:
        by_route[r.route_name] = by_route.get(r.route_name, 0) + r.passenger_count
        by_hour[r.travel_hour] = by_hour.get(r.travel_hour, 0) + r.passenger_count
        by_stop[r.stop_name] = by_stop.get(r.stop_name, 0) + r.passenger_count
    return jsonify({
        "routes": sorted([{"name": k, "passengers": v} for k,v in by_route.items()], key=lambda x:-x["passengers"])[:12],
        "hours": [{"hour": f"{h:02d}:00", "passengers": by_hour.get(h,0)} for h in range(24)],
        "stops": sorted([{"name": k, "passengers": v} for k,v in by_stop.items()], key=lambda x:-x["passengers"])[:12],
        "record_count": len(rows)
    })

@app.route("/api/map-data")
@login_required
def api_map_data():
    uid = session["user_id"]
    rows = TransportRecord.query.join(Dataset).filter(Dataset.owner_id == uid).all()
    # Only rows with valid coordinates are plotted. Sample data is explicitly illustrative.
    points = [{"route": r.route_name, "stop": r.stop_name, "lat": r.latitude, "lon": r.longitude,
               "passengers": r.passenger_count} for r in rows if r.latitude is not None and r.longitude is not None]
    return jsonify(points)

@app.route("/admin")
@login_required
@admin_required
def admin():
    return render_template("admin.html", users=User.query.count(), datasets=Dataset.query.count(),
                           records=TransportRecord.query.count())

@app.route("/export/csv")
@login_required
def export_csv():
    uid = session["user_id"]
    rows = TransportRecord.query.join(Dataset).filter(Dataset.owner_id == uid).all()
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["route_id","route_name","stop_name","latitude","longitude","travel_date","travel_hour","passenger_count","trip_count"])
    for r in rows:
        writer.writerow([r.route_id,r.route_name,r.stop_name,r.latitude,r.longitude,r.travel_date,r.travel_hour,r.passenger_count,r.trip_count])
    mem = io.BytesIO(output.getvalue().encode("utf-8")); mem.seek(0)
    return send_file(mem, mimetype="text/csv", as_attachment=True, download_name="transitpulse_analytics.csv")

@app.errorhandler(413)
def too_large(_):
    flash("File is too large. Maximum upload size is 10 MB.", "danger")
    return redirect(url_for("datasets"))

if __name__ == "__main__":
    app.run(debug=True)
