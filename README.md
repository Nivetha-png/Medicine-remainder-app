# Medicine Reminder
A Flask web app to schedule and track daily medicines, with login, on-page due alerts and email reminders.

## Run
    pip install -r requirements.txt
    python app.py
Open http://127.0.0.1:5000

## Settings (environment variables, all optional)
- `DATABASE_URL`: MySQL, e.g. `mysql+pymysql://user:password@localhost/medicine` (default: SQLite)
- `SECRET_KEY`: any long random text (keeps you logged in after restarts)
- `SMTP_USER`, `SMTP_PASSWORD`: Gmail address and app password, for email reminders
- `HOST=0.0.0.0`: open from a phone on the same Wi-Fi at http://LAPTOP-IP:5000

Times use the clock of the computer running the app. For learning use; do not rely on it for critical medication.
