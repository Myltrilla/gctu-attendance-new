import sqlite3, os, io, secrets, base64, random
from flask import Flask, request, redirect, url_for, session
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import date, datetime, timedelta
import qrcode

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "gctu-secret-123")
DB = "attendance.db"

def db():
    c = sqlite3.connect(DB)
    c.row_factory = sqlite3.Row
    return c

def init():
    con = db()
    con.execute("CREATE TABLE IF NOT EXISTS users (id INTEGER PRIMARY KEY, name TEXT, email TEXT UNIQUE, password TEXT, role TEXT, phone TEXT)")
    con.execute("CREATE TABLE IF NOT EXISTS attendance (id INTEGER PRIMARY KEY, student_email TEXT, course TEXT, date TEXT, status TEXT)")
    con.execute("CREATE TABLE IF NOT EXISTS classes (id INTEGER PRIMARY KEY, course TEXT, lecturer_email TEXT)")
    con.execute("CREATE TABLE IF NOT EXISTS enrollments (class_id INTEGER, student_email TEXT)")
    con.execute("CREATE TABLE IF NOT EXISTS sessions (code TEXT PRIMARY KEY, class_id INTEGER, course TEXT, date TEXT, created_at TEXT)")
    con.execute("CREATE TABLE IF NOT EXISTS codes (code TEXT PRIMARY KEY, student_email TEXT, course TEXT, date TEXT, used INTEGER DEFAULT 0)")
    con.commit(); con.close()
init()

def header():
    name = session.get("name", "")
    role = session.get("role", "")
    top = f"<p>Hi <b>{name}</b> <span class='badge'>{role}</span> | <a href='/logout'>Logout</a></p>" if name else ""
    return f"""
<style>
body{{font-family:Inter,Arial;background:#f1f5f9;margin:0;padding:16px}}
.card{{max-width:540px;margin:16px auto;background:white;padding:24px;border-radius:16px;box-shadow:0 4px 20px rgba(0,0,0,0.08)}}
h2{{color:#1e40af;margin:0}} h3{{color:#0f172a}}
input,select{{width:100%;padding:12px;margin:6px 0;border:1px solid #cbd5e1;border-radius:10px;box-sizing:border-box}}
button{{background:#2563eb;color:white;border:none;padding:12px 20px;border-radius:10px;width:100%;font-weight:bold;cursor:pointer;margin-top:8px}}
button:hover{{background:#1d4ed8}}
a{{color:#2563eb;text-decoration:none}}
.badge{{background:#dcfce7;color:#166534;padding:6px 12px;border-radius:20px;font-weight:bold;font-size:12px}}
.code{{font-size:32px;letter-spacing:6px;text-align:center;background:#eff6ff;padding:16px;border-radius:12px;border:2px dashed #2563eb}}
.whatsapp{{background:#25D366 !important}}
ul{{padding-left:18px}} li{{margin:6px 0}}
</style>
<div class="card">
<h2>🎓 GCTU Attendance</h2>
{top}
<hr>
"""

def footer():
    return "</div>"

# ---------- SETUP ADMIN ----------
@app.route("/setup-admin", methods=["GET","POST"])
def setup_admin():
    con = db()
    exists = con.execute("SELECT * FROM users WHERE role='admin'").fetchone()
    if exists:
        con.close()
        return header() + "<p>Admin already exists. Go to <a href='/login'>Login</a></p>" + footer()
    if request.method == "POST":
        con.execute("INSERT INTO users (name,email,password,role,phone) VALUES (?,?,?,'admin',?)",
                    (request.form["name"], request.form["email"], generate_password_hash(request.form["password"]), request.form.get("phone","")))
        con.commit(); con.close()
        return header() + "<p>Admin created!</p><a href='/login'>Login now</a>" + footer()
    con.close()
    return header() + """
    <h3>Create Admin</h3>
    <form method="POST">
    Name: <input name="name" required>
    Email: <input name="email" required>
    Phone WhatsApp (233...): <input name="phone" placeholder="233201234567">
    Password: <input name="password" type="password" required>
    <button>Create Admin</button>
    </form>
    """ + footer()

# ---------- LOGIN ----------
@app.route("/login", methods=["GET","POST"])
def login():
    if request.method == "POST":
        con = db()
        u = con.execute("SELECT * FROM users WHERE email=?", (request.form["email"],)).fetchone()
        con.close()
        if u and check_password_hash(u["password"], request.form["password"]):
            session["user_id"]=u["id"]; session["name"]=u["name"]; session["role"]=u["role"]; session["email"]=u["email"]
            return redirect("/dashboard")
        return header() + "<p>Wrong email/password</p><a href='/login'>Try again</a>" + footer()
    return header() + """
    <h3>Login</h3>
    <form method="POST">
    Email: <input name="email" required>
    Password: <input name="password" type="password" required>
    <button>Login</button>
    </form>
    <p>No admin yet? <a href="/setup-admin">Create Admin</a></p>
    """ + footer()

@app.route("/logout")
def logout():
    session.clear()
    return redirect("/login")

# ---------- DASHBOARD ----------
@app.route("/")
@app.route("/dashboard")
def dashboard():
    if "user_id" not in session:
        return redirect("/login")
    role = session["role"]
    if role == "admin":
        con=db(); users=con.execute("SELECT * FROM users").fetchall(); con.close()
        rows="".join([f"<li>{u['name']} - {u['email']} - {u['role']} - {u['phone'] or ''}</li>" for u in users])
        return header() + f"""
        <h3>Admin Dashboard</h3>
        <h4>Add User</h4>
        <form method="POST" action="/add-user">
        Name: <input name="name" required>
        Email: <input name="email" required>
        Phone WhatsApp (233...): <input name="phone" placeholder="233201234567" required>
        Password: <input name="password" required>
        Role: <select name="role"><option>lecturer</option><option>student</option></select>
        <button>Add User</button></form>
        <h4>All Users</h4><ul>{rows}</ul>
        <form method="POST" action="/clear-attendance" onsubmit="return confirm('Clear ALL attendance? This cannot be undone.')">
        <button style="background:#dc2626;">🗑️ Clear Test Attendance</button>
        </form>
        """ + footer()
    if role == "lecturer":
        return header() + """
        <h3>Lecturer Dashboard</h3>
        <a href="/my-classes"><button>📚 My Classes + Create QR</button></a>
        <a href="/view-attendance"><button>📋 View All Attendance</button></a>
        """ + footer()
    con=db(); rows=con.execute("SELECT * FROM attendance WHERE student_email=? ORDER BY date DESC", (session["email"],)).fetchall(); con.close()
    html="".join([f"<li>{r['date']} - {r['course']} - <b>{r['status']}</b></li>" for r in rows]) or "No attendance yet"
    return header() + f"<h3>My Attendance</h3><ul>{html}</ul><a href='/enter-code'><button>🔑 Enter My Check-in Code</button></a>" + footer()

@app.route("/clear-attendance", methods=["POST"])
def clear_attendance():
    if session.get("role") != "admin":
        return redirect("/login")
    con = db()
    con.execute("DELETE FROM attendance")
    con.execute("DELETE FROM codes")
    con.execute("DELETE FROM sessions")
    con.commit()
    con.close()
    return redirect("/dashboard")

@app.route("/add-user", methods=["POST"])
def add_user():
    if session.get("role")!="admin": return redirect("/login")
    con=db()
    try:
        con.execute("INSERT INTO users (name,email,password,role,phone) VALUES (?,?,?,?,?)",
                    (request.form["name"], request.form["email"], generate_password_hash(request.form["password"]), request.form["role"], request.form.get("phone","")))
        con.commit()
    except: pass
    con.close()
    return redirect("/dashboard")

# ---------- CLASSES ----------
@app.route("/my-classes")
def my_classes():
    if session.get("role") != "lecturer": return redirect("/login")
    con = db()
    classes = con.execute("SELECT * FROM classes WHERE lecturer_email=?", (session["email"],)).fetchall()
    students = con.execute("SELECT * FROM users WHERE role='student'").fetchall()
    html = ""
    for c in classes:
        enrolled = con.execute("SELECT student_email FROM enrollments WHERE class_id=?", (c["id"],)).fetchall()
        enrolled_emails = [e["student_email"] for e in enrolled]
        opts = "".join([f"<option value='{s['email']}'>{s['name']} ({s['email']})</option>" for s in students if s["email"] not in enrolled_emails])
        members = ", ".join(enrolled_emails) or "No students yet"
        html += f"""
        <hr><b>{c['course']}</b><br>Students: {members}<br><br>
        <form method="POST" action="/enroll">
        <input type="hidden" name="class_id" value="{c['id']}">
        <select name="student_email">{opts}</select>
        <button>Add Student to Class</button>
        </form>
        <form method="POST" action="/create-session">
        <input type="hidden" name="class_id" value="{c['id']}">
        <input type="hidden" name="course" value="{c['course']}">
        <button>Create QR Code (Auto - changes every 35 sec)</button>
        </form>
        """
    con.close()
    return header() + f"""
    <h3>My Classes</h3>
    <form method="POST" action="/create-class">
    Class / Course Name: <input name="course" required>
    <button>Create Class</button></form>
    {html}
    <br><a href="/dashboard">Back</a>
    """ + footer()

@app.route("/create-class", methods=["POST"])
def create_class():
    if session.get("role") != "lecturer": return redirect("/login")
    con=db(); con.execute("INSERT INTO classes (course, lecturer_email) VALUES (?,?)", (request.form["course"], session["email"])); con.commit(); con.close()
    return redirect("/my-classes")

@app.route("/enroll", methods=["POST"])
def enroll():
    if session.get("role") != "lecturer": return redirect("/login")
    con=db(); con.execute("INSERT INTO enrollments (class_id, student_email) VALUES (?,?)", (request.form["class_id"], request.form["student_email"])); con.commit(); con.close()
    return redirect("/my-classes")

# ---------- QR + WHATSAPP CODE - AUTO QR ----------
@app.route("/create-session", methods=["POST"])
def create_session():
    if session.get("role") != "lecturer": return redirect("/login")
    code = secrets.token_hex(4)
    con=db()
    con.execute("INSERT INTO sessions (code, class_id, course, date, created_at) VALUES (?,?,?,?,?)",
                (code, request.form["class_id"], request.form["course"], str(date.today()), datetime.now().isoformat()))
    con.commit(); con.close()
    url = request.host_url + "scan/" + code
    img = qrcode.make(url)
    buf = io.BytesIO(); img.save(buf, format="PNG"); buf.seek(0)
    b64 = base64.b64encode(buf.getvalue()).decode()
    course = request.form['course']
    class_id = request.form['class_id']
    return header() + f"""
    <h3>QR for {course}</h3>
    <p>Valid for <b>35 SECONDS ONLY</b> - Changes automatically!</p>
    <p>New QR in: <b id="count">35</b> sec</p>
    <div style="text-align:center"><img src="data:image/png;base64,{b64}" width="250"></div>
    <p style="text-align:center">Students scan now!</p>
    <a href="/session/{code}"><button>👀 See Live List - Who Checked In</button></a>
    <form id="autoForm" method="POST" action="/create-session" style="display:none;">
    <input type="hidden" name="class_id" value="{class_id}">
    <input type="hidden" name="course" value="{course}">
    </form>
    <script>
    let s = 35;
    setInterval(function(){{
        s--;
        document.getElementById('count').innerText = s;
        if(s <= 0){{ document.getElementById('autoForm').submit(); }}
    }}, 1000);
    </script>
    <a href="/my-classes">Back / Stop Auto QR</a>
    """ + footer()

@app.route("/scan/<code>")
def scan(code):
    if "user_id" not in session: return redirect("/login")
    if session.get("role") != "student":
        return header() + "<p>Only students can scan.</p>" + footer()
    con=db()
    s = con.execute("SELECT * FROM sessions WHERE code=?", (code,)).fetchone()
    if not s:
        con.close(); return header() + "<p>Invalid QR code.</p>" + footer()
    created = datetime.fromisoformat(s["created_at"])
    if datetime.now() - created > timedelta(seconds=35):
        con.close(); return header() + "<p>This QR expired after 35 seconds. Ask lecturer for a new one.</p>" + footer()
    enrolled = con.execute("SELECT * FROM enrollments WHERE class_id=? AND student_email=?", (s["class_id"], session["email"])).fetchone()
    if not enrolled:
        con.close(); return header() + "<p>You are NOT in this class. You cannot check in.</p>" + footer()
    me = con.execute("SELECT * FROM users WHERE email=?", (session["email"],)).fetchone()
    my_phone = me["phone"] if me and me["phone"] else ""
    unique = str(random.randint(100000, 999999))
    old = con.execute("SELECT * FROM attendance WHERE student_email=? AND course=? AND date=? AND status='Pending'", (session["email"], s["course"], s["date"])).fetchone()
    if not old:
        con.execute("INSERT INTO codes (code, student_email, course, date) VALUES (?,?,?,?)", (unique, session["email"], s["course"], s["date"]))
        con.execute("INSERT INTO attendance (student_email,course,date,status) VALUES (?,?,?,'Pending')", (session["email"], s["course"], s["date"]))
        con.commit()
    else:
        c2 = con.execute("SELECT * FROM codes WHERE student_email=? AND course=? AND date=? AND used=0", (session["email"], s["course"], s["date"])).fetchone()
        unique = c2["code"] if c2 else unique
    con.close()
    wa_link = f"https://wa.me/{my_phone}?text=Your GCTU check-in code for {s['course']} is {unique}. Enter it in the app to complete check-in."
    return header() + f"""
    <h3>Step 1 Done ✅</h3>
    <p>Your unique code has been sent to your WhatsApp</p>
    <a href="{wa_link}" target="_blank"><button class="whatsapp">📱 Send Code to My WhatsApp</button></a>
    <p style="text-align:center">Tap green button, send message to yourself on WhatsApp, then come back.</p>
    <a href="/enter-code"><button>➡️ I Have My Code - Enter It</button></a>
    """ + footer()

@app.route("/enter-code", methods=["GET","POST"])
def enter_code():
    if "user_id" not in session: return redirect("/login")
    if session.get("role") != "student": return redirect("/login")
    if request.method == "POST":
        con=db()
        c = con.execute("SELECT * FROM codes WHERE code=? AND student_email=? AND used=0", (request.form["code"], session["email"])).fetchone()
        if not c:
            con.close(); return header() + "<p>❌ Wrong code or already used. Check your WhatsApp.</p><a href='/enter-code'>Try again</a>" + footer()
        con.execute("UPDATE codes SET used=1 WHERE code=?", (request.form["code"],))
        con.execute("UPDATE attendance SET status='Present' WHERE student_email=? AND course=? AND date=?", (session["email"], c["course"], c["date"]))
        con.commit(); con.close()
        return header() + f"<h3>✅ Final Check-in Complete!</h3><p>You are now <b>Present</b> for {c['course']}</p><a href='/dashboard'>View My Attendance</a>" + footer()
    con = db()
    code_row = con.execute("SELECT code, course FROM codes WHERE student_email=? AND used=0 ORDER BY rowid DESC LIMIT 1", (session["email"],)).fetchone()
    user_row = con.execute("SELECT phone FROM users WHERE email=?", (session["email"],)).fetchone()
    my_code = code_row["code"] if code_row else ""
    my_course = code_row["course"] if code_row else ""
    my_phone = user_row["phone"] if user_row and user_row["phone"] else ""
    con.close()
    if not my_code:
        return header() + "<h3>Final Check-in</h3><p style='color:red; font-weight:bold;'>⚠️ No code found yet.<br>Please scan the QR code in class FIRST, then come back here.</p><a href='/dashboard'>Back to Dashboard</a>" + footer()
    wa_link = f"https://wa.me/{my_phone}?text=Your GCTU check-in code for {my_course} is {my_code}. Enter it in the app to complete check-in."
    return header() + f"""
    <h3>Final Check-in</h3>
    <div style="background:#e8f5e9; padding:15px; border-radius:10px; text-align:center; margin-bottom:15px;">
      <p style="margin:0 0 10px; font-weight:bold;">Step 1: Get your code on WhatsApp</p>
      <a href="{wa_link}" target="_blank" style="display:block; background:#25D366; color:white; padding:12px; border-radius:8px; text-decoration:none; font-weight:bold;">📱 Send Code to My WhatsApp</a>
      <p style="font-size:13px; margin:10px 0 0;">Tap it, WhatsApp opens, press Send ➤, your code is in the message.</p>
    </div>
    <p>Enter the 6-digit code from your WhatsApp:</p>
    <form method="POST">
    <input name="code" placeholder="e.g. 482913" required style="font-size:24px;text-align:center;letter-spacing:6px">
    <button>Confirm Check-in</button>
    </form>
    """ + footer()

@app.route("/session/<code>")
def session_view(code):
    if session.get("role") != "lecturer": return redirect("/login")
    con=db()
    s = con.execute("SELECT * FROM sessions WHERE code=?", (code,)).fetchone()
    if not s:
        con.close(); return header() + "<p>Session not found</p>" + footer()
    rows = con.execute("SELECT * FROM attendance WHERE course=? AND date=?", (s["course"], s["date"])).fetchall()
    con.close()
    html = "".join([f"<li>{r['student_email']} - <b>{r['status']}</b></li>" for r in rows]) or "Nobody scanned yet - refresh this page"
    return header() + f"<h3>Live List - {s['course']}</h3><ul>{html}</ul><a href='/session/{code}'><button>Refresh</button></a><br><a href='/my-classes'>Back</a>" + footer()

@app.route("/view-attendance")
def view_attendance():
    if "user_id" not in session: return redirect("/login")
    con=db(); rows=con.execute("SELECT * FROM attendance ORDER BY date DESC").fetchall(); con.close()
    html="".join([f"<li>{r['date']} - {r['student_email']} - {r['course']} - {r['status']}</li>" for r in rows]) or "None yet"
    return header() + f"<h3>All Attendance</h3><ul>{html}</ul><a href='/dashboard'>Back</a>" + footer()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))
