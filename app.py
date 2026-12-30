import os, secrets, smtplib, threading, time
from datetime import datetime, date
from email.message import EmailMessage
from functools import wraps
from flask import Flask, render_template, request, redirect, session, flash, abort, jsonify
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.config["SECRET_KEY"] = os.getenv("SECRET_KEY") or secrets.token_hex(32)
app.config["SQLALCHEMY_DATABASE_URI"] = os.getenv("DATABASE_URL", "sqlite:///reminder.db")
db = SQLAlchemy(app)


class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password = db.Column(db.String(255), nullable=False)


class Medicine(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    name = db.Column(db.String(80), nullable=False)
    dose = db.Column(db.String(40), nullable=False)
    at = db.Column(db.String(5), nullable=False)  # HH:MM
    taken_on = db.Column(db.Date)
    emailed_on = db.Column(db.Date)


@app.before_request
def csrf():
    session.setdefault("csrf", secrets.token_hex(16))
    if request.method == "POST" and request.form.get("csrf") != session["csrf"]:
        abort(400)


app.jinja_env.globals["now"] = lambda: datetime.now().strftime("%H:%M")


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if "user" not in session:
            return redirect("/login")
        return view(*args, **kwargs)
    return wrapped


def own(med_id):
    return Medicine.query.filter_by(id=med_id, user_id=session["user"]).first_or_404()


@app.route("/register", methods=["GET", "POST"], endpoint="register")
@app.route("/login", methods=["GET", "POST"], endpoint="login")
def auth():
    new = request.path == "/register"
    if request.method == "POST":
        email = request.form["email"].strip().lower()
        password = request.form["password"]
        user = User.query.filter_by(email=email).first()
        if new and (user or len(password) < 8):
            flash("Use a new email and a password of 8 or more characters.")
        elif not new and not (user and check_password_hash(user.password, password)):
            flash("Email or password is wrong.")
        else:
            if new:
                user = User(email=email, password=generate_password_hash(password))
                db.session.add(user)
                db.session.commit()
            session["user"] = user.id
            return redirect("/")
    return render_template("auth.html", new=new)


@app.post("/logout")
def logout():
    session.clear()
    return redirect("/login")


@app.route("/")
@login_required
def home():
    meds = Medicine.query.filter_by(user_id=session["user"]).order_by(Medicine.at).all()
    return render_template("home.html", meds=meds, today=date.today(), edit=None)


@app.post("/save")
@app.post("/save/<int:med_id>")
@login_required
def save(med_id=None):
    name, dose, at = (request.form[k].strip() for k in ("name", "dose", "at"))
    try:
        at = datetime.strptime(at, "%H:%M").strftime("%H:%M")
    except ValueError:
        abort(400)
    if not name or not dose:
        abort(400)
    med = own(med_id) if med_id else Medicine(user_id=session["user"])
    if med.at != at:
        med.emailed_on = None
    med.name, med.dose, med.at = name, dose, at
    db.session.add(med)
    db.session.commit()
    return redirect("/")


@app.route("/edit/<int:med_id>")
@login_required
def edit(med_id):
    return render_template("home.html", meds=[], today=date.today(), edit=own(med_id))


@app.post("/taken/<int:med_id>")
@login_required
def taken(med_id):
    own(med_id).taken_on = date.today()
    db.session.commit()
    return redirect("/")


@app.post("/delete/<int:med_id>")
@login_required
def delete(med_id):
    db.session.delete(own(med_id))
    db.session.commit()
    return redirect("/")


def due(query):
    now, today = datetime.now().strftime("%H:%M"), date.today()
    return [m for m in query if m.at <= now and m.taken_on != today]


@app.route("/due")
@login_required
def due_now():
    meds = due(Medicine.query.filter_by(user_id=session["user"]))
    return jsonify([f"{m.name} ({m.dose})" for m in meds])


def send_email(to, text):
    msg = EmailMessage()
    msg["Subject"], msg["From"], msg["To"] = "Medicine reminder", os.environ["SMTP_USER"], to
    msg.set_content(text)
    with smtplib.SMTP_SSL(os.getenv("SMTP_HOST", "smtp.gmail.com"), 465, timeout=20) as s:
        s.login(os.environ["SMTP_USER"], os.environ["SMTP_PASSWORD"])
        s.send_message(msg)


def send_reminders():
    for m in due(Medicine.query.all()):
        if m.emailed_on != date.today():
            send_email(db.session.get(User, m.user_id).email, f"Time to take {m.name}, {m.dose} ({m.at}).")
            m.emailed_on = date.today()
            db.session.commit()


def worker():
    while True:
        with app.app_context():
            try:
                send_reminders()
            except Exception:
                app.logger.exception("Reminder email failed")
        time.sleep(60)


with app.app_context():
    db.create_all()

if __name__ == "__main__":
    if os.getenv("SMTP_USER"):
        threading.Thread(target=worker, daemon=True).start()
    app.run(host=os.getenv("HOST", "127.0.0.1"), port=5000)
