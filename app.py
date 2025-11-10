import os
import sqlite3
import threading
from datetime import datetime
from random import choice
from flask import Flask, render_template_string, request, redirect, jsonify, session
from apscheduler.schedulers.background import BackgroundScheduler

app = Flask(__name__)
app.secret_key = "supersecretkey"

# ---------------- DATABASE FILES ----------------
USER_DB = "users.db"
EMAIL_DB = "emails.db"

scheduler = BackgroundScheduler()
scheduler.last_run_time = None
RUN_MODE = "schedule"

# ---------------- INIT DATABASES ----------------
def init_user_db():
    conn = sqlite3.connect(USER_DB)
    c = conn.cursor()
    c.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            email TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL
        )
    """)
    conn.commit()
    conn.close()

def init_email_db():
    conn = sqlite3.connect(EMAIL_DB)
    c = conn.cursor()
    c.execute("""
        CREATE TABLE IF NOT EXISTS emails (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            account TEXT,
            recipient TEXT,
            subject TEXT,
            sent_time TEXT,
            follow_up_sent INTEGER DEFAULT 0,
            bounced INTEGER DEFAULT 0,
            replied INTEGER DEFAULT 0
        )
    """)
    conn.commit()
    conn.close()

# ---------------- SIMULATED EMAIL LOGIC ----------------
def schedule_emails():
    print("📧 Simulating email sending...")
    conn = sqlite3.connect(EMAIL_DB)
    c = conn.cursor()

    statuses = ["sent", "followup", "bounced", "replied", "notreplied"]
    for i in range(3):
        status = choice(statuses)
        sent_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        follow_up_sent = 1 if status == "followup" else 0
        bounced = 1 if status == "bounced" else 0
        replied = 1 if status == "replied" else 0

        c.execute("""
            INSERT INTO emails (account, recipient, subject, sent_time, follow_up_sent, bounced, replied)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (
            "token",
            f"recipient{i}@example.com",
            "Initial Email",
            sent_time,
            follow_up_sent,
            bounced,
            replied
        ))

    conn.commit()
    conn.close()
    scheduler.last_run_time = datetime.now()
    print("✅ Emails simulated successfully.")

# ---------------- LOGIN/REGISTER HTML ----------------
HTML_PAGE = """
<!DOCTYPE html>
<html>
<head>
    <title>{{ title }}</title>
    <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.0/dist/css/bootstrap.min.css" rel="stylesheet">
    <style>
        body { background: linear-gradient(135deg,#a8edea,#fed6e3);
               height:100vh; display:flex; justify-content:center; align-items:center; font-family:'Poppins'; }
        .card { background:white; padding:30px; border-radius:20px;
                box-shadow:0 5px 15px rgba(0,0,0,0.2); width:380px; }
        h2 { text-align:center; margin-bottom:20px; }
        .alert { text-align:center; }
        .link-btn { text-align:center; margin-top:10px; }
    </style>
</head>
<body>
    <div class="card">
        <h2>{{ title }}</h2>

        {% if message %}
        <div class="alert alert-{{ 'success' if success else 'danger' }}">{{ message }}</div>
        {% endif %}

        <form method="POST" action="{{ action }}">
            <div class="mb-3">
                <label>Email</label>
                <input type="email" name="email" class="form-control" required>
            </div>

            <div class="mb-3">
                <label>Password</label>
                <input type="password" name="password" class="form-control" required>
            </div>

            <button type="submit" class="btn btn-primary w-100">{{ button_text }}</button>
        </form>

        <div class="link-btn">
            {% if title == "Login" %}
                <p>Don’t have an account? <a href="/register">Register</a></p>
            {% else %}
                <p>Already have an account? <a href="/">Login</a></p>
            {% endif %}
        </div>
    </div>
</body>
</html>
"""

# ---------------- LOGIN ROUTES ----------------
@app.route('/')
def login_page():
    return render_template_string(HTML_PAGE, title="Login", action="/login", button_text="Login", message=None, success=False)

@app.route('/register')
def register_page():
    return render_template_string(HTML_PAGE, title="Register", action="/register", button_text="Register", message=None, success=False)

@app.route('/login', methods=['POST'])
def login():
    email = request.form['email']
    password = request.form['password']

    conn = sqlite3.connect(USER_DB)
    c = conn.cursor()
    c.execute("SELECT password FROM users WHERE email=?", (email,))
    user = c.fetchone()
    conn.close()

    if user and user[0] == password:
        session['user'] = email
        return redirect('/dashboard')
    else:
        return render_template_string(HTML_PAGE, title="Login", action="/login", button_text="Login",
                                      message="Invalid email or password. Try again!", success=False)

@app.route('/register', methods=['POST'])
def register():
    email = request.form['email']
    password = request.form['password']

    try:
        conn = sqlite3.connect(USER_DB)
        c = conn.cursor()
        c.execute("INSERT INTO users (email, password) VALUES (?, ?)", (email, password))
        conn.commit()
        conn.close()
        return render_template_string(HTML_PAGE, title="Login", action="/login", button_text="Login",
                                      message="Registration successful! Please login.", success=True)
    except sqlite3.IntegrityError:
        return render_template_string(HTML_PAGE, title="Register", action="/register", button_text="Register",
                                      message="Email already registered!", success=False)

@app.route('/logout')
def logout():
    session.pop('user', None)
    return redirect('/')

# ---------------- DASHBOARD HTML ----------------
DASHBOARD_HTML = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <title>Email Automation Dashboard</title>
    <link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.0/dist/css/bootstrap.min.css">
    <style>
        body { background-color: #f8f9fa; font-family: 'Poppins', sans-serif; }
        h1 { text-align: center; font-weight: 700; margin-top: 20px; }
        .card { border-radius: 15px; box-shadow: 0 2px 10px rgba(0,0,0,0.1); }
        .status-pill { padding: 5px 12px; border-radius: 8px; color: white; font-size: 0.85rem; }
        .sent { background-color: #28a745; }
        .followup { background-color: #0d6efd; }
        .bounced { background-color: #dc3545; }
        .replied { background-color: #ffc107; color: #212529; }
        .notreplied { background-color: #6c757d; }
    </style>
</head>
<body>
    <div class="container mt-4">
        <div class="d-flex justify-content-between align-items-center">
            <h1>Email Automation</h1>
            <a href="/logout" class="btn btn-danger">Logout</a>
        </div>

        <div class="card p-4 mb-4">
            <div class="d-flex justify-content-between align-items-center">
                <div>
                    <p>Running: <strong id="status">No</strong></p>
                    <p>Last Run: <span id="last-run">N/A</span></p>
                    <p>Mode: <strong id="mode">Schedule</strong></p>
                </div>
                <div>
                    <button class="btn btn-success" onclick="startSchedule()">Start</button>
                    <button class="btn btn-danger" onclick="stopSchedule()">Stop</button>
                    <button class="btn btn-primary" onclick="triggerNow()">Trigger</button>
                    <button class="btn btn-warning" onclick="toggleMode()">Switch Mode</button>
                </div>
            </div>
        </div>

        <div class="card p-3">
            <h5>📬 Email Logs</h5>
            <table class="table table-striped align-middle">
                <thead>
                    <tr>
                        <th>ID</th>
                        <th>Account</th>
                        <th>Recipient</th>
                        <th>Subject</th>
                        <th>Sent Time</th>
                        <th>Status</th>
                    </tr>
                </thead>
                <tbody id="log-table"></tbody>
            </table>
        </div>
    </div>

    <script>
        async function fetchLogs() {
            const res = await fetch("/logs");
            const data = await res.json();
            const table = document.getElementById("log-table");
            table.innerHTML = "";
            data.logs.forEach(row => {
                let cls = row.status.toLowerCase().replace(" ", "");
                table.innerHTML += `
                    <tr>
                        <td>${row.id}</td>
                        <td>${row.account}</td>
                        <td>${row.recipient}</td>
                        <td>${row.subject}</td>
                        <td>${row.sent_time || "N/A"}</td>
                        <td><span class="status-pill ${cls}">${row.status}</span></td>
                    </tr>`;
            });
        }

        async function fetchStatus() {
            const res = await fetch("/status");
            const data = await res.json();
            document.getElementById("status").textContent = data.running ? "Yes" : "No";
            document.getElementById("last-run").textContent = data.last_run || "N/A";
            document.getElementById("mode").textContent = data.mode === "always" ? "Always-On" : "Schedule";
        }

        async function startSchedule() { await fetch("/start"); fetchStatus(); }
        async function stopSchedule() { await fetch("/stop"); fetchStatus(); }
        async function triggerNow() { await fetch("/trigger"); fetchStatus(); }
        async function toggleMode() { await fetch("/toggle_mode"); fetchStatus(); }

        setInterval(fetchLogs, 3000);
        setInterval(fetchStatus, 3000);
        fetchLogs();
        fetchStatus();
    </script>
</body>
</html>
"""

# ---------------- DASHBOARD ROUTES ----------------
@app.route('/dashboard')
def dashboard():
    if 'user' not in session:
        return redirect('/')
    return render_template_string(DASHBOARD_HTML)

@app.route('/logs')
def logs():
    conn = sqlite3.connect(EMAIL_DB)
    c = conn.cursor()
    c.execute("SELECT id, account, recipient, subject, sent_time, follow_up_sent, bounced, replied FROM emails ORDER BY id DESC")
    rows = c.fetchall()
    conn.close()

    logs = []
    for r in rows:
        id_, account, recipient, subject, sent_time, follow_up_sent, bounced, replied = r

        if bounced:
            status = "Bounced"
        elif replied:
            status = "Replied"
        elif follow_up_sent:
            status = "Follow-up Sent"
        elif sent_time:
            status = "Sent"
        else:
            status = "Not Replied"

        logs.append({
            "id": id_,
            "account": account,
            "recipient": recipient,
            "subject": subject,
            "sent_time": sent_time,
            "status": status
        })
    return jsonify({"logs": logs})

@app.route('/status')
def status():
    running = scheduler.running
    last_run = scheduler.last_run_time
    return jsonify({
        "running": running,
        "last_run": last_run.strftime("%Y-%m-%d %H:%M:%S") if last_run else None,
        "mode": RUN_MODE
    })

@app.route('/start')
def start():
    if not scheduler.running:
        scheduler.start()
    return jsonify({"message": "Scheduler started"})

@app.route('/stop')
def stop():
    if scheduler.running:
        scheduler.shutdown(wait=False)
    return jsonify({"message": "Scheduler stopped"})

@app.route('/trigger')
def trigger():
    threading.Thread(target=run_schedule_now).start()
    return jsonify({"message": "Triggered manually"})

@app.route('/toggle_mode')
def toggle_mode():
    global RUN_MODE
    RUN_MODE = "always" if RUN_MODE == "schedule" else "schedule"
    restart_scheduler()
    return jsonify({"message": f"Switched to {RUN_MODE} mode"})

# ---------------- BACKGROUND JOB ----------------
def run_schedule_now():
    schedule_emails()

def restart_scheduler():
    global scheduler
    try:
        if scheduler.running:
            scheduler.shutdown(wait=False)
    except:
        pass

    scheduler = BackgroundScheduler()
    scheduler.last_run_time = None

    if RUN_MODE == "always":
        scheduler.add_job(run_schedule_now, 'interval', minutes=2)
        print("⚡ Always-On Mode (every 2 minutes)")
    else:
        scheduler.add_job(run_schedule_now, 'cron', hour='9,13,18')
        print("🕒 Schedule Mode (9AM, 1PM, 6PM)")

    scheduler.start()

# ---------------- MAIN ----------------
if __name__ == '__main__':
    init_user_db()
    init_email_db()
    restart_scheduler()
    print("🚀 Running on http://127.0.0.1:5001")
    app.run(debug=True, port=5001)
