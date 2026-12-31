"""
Routes and views for the flask application.
"""
from datetime import datetime, timedelta
import os
from pathlib import Path
from functools import wraps
from flask import render_template, request, redirect, url_for, session, send_file, jsonify
from authlib.integrations.flask_client import OAuth
from dotenv import load_dotenv
from werkzeug.middleware.proxy_fix import ProxyFix
from NUMT_SAEMO.credit_conversion import get_credit
from NUMT_SAEMO import app
from NUMT_SAEMO.db import (
    get_athing,
    get_current_schedule_json,
    get_schedule,
    insert_schedule,
)
import mysql.connector

from flask import request, render_template
from datetime import datetime
from zoneinfo import ZoneInfo
import mysql.connector
import os

BASE_DIR = Path(__file__).resolve().parent
for env_file in (BASE_DIR / ".env", BASE_DIR.parent / ".env"):
    load_dotenv(env_file)

app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)

def require_env(name):
    value = os.getenv(name)
    if not value:
        raise RuntimeError(
            f"{name} is missing. Set it at the top of "
            "/var/www/www_saemo_sk_wsgi.py and Reload the web app."
        )
    return value
app.secret_key = require_env("FLASK_SECRET_KEY")

app.config.update(
    SESSION_COOKIE_SECURE=True,
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    PREFERRED_URL_SCHEME="https",
    PERMANENT_SESSION_LIFETIME=timedelta(days=7),
)

oauth = OAuth(app)
oauth.register(
    name="google",
    client_id=require_env("GOOGLE_CLIENT_ID"),
    client_secret=require_env("GOOGLE_CLIENT_SECRET"),
    server_metadata_url="https://accounts.google.com/.well-known/openid-configuration",
    client_kwargs={"scope": "openid email profile"},
)


def login_required(f):
    @wraps(f)
    def wrapped(*args, **kwargs):
        if "user" not in session:
            return redirect(url_for("login"))
        return f(*args, **kwargs)
    return wrapped

@app.route("/")
@app.route("/diastema-cohaerens")
def home():
    return render_template("index.html", title="DOMOV", year=datetime.now().year)

@app.route("/diastema-cohaerens/Prihlásenie")
def login():
    user = session.get("user")
    return render_template(
        "login.html",
        title="Prihlásenie",
        status="logged" if user else "nonlogged",
        user=user,
    )

@app.route("/diastema-cohaerens/login/google")
def google_login():
    redirect_uri = url_for("google_auth", _external=True)
    return oauth.google.authorize_redirect(redirect_uri)

@app.route("/diastema-cohaerens/auth")
def google_auth():
    token = oauth.google.authorize_access_token()
    info = token["userinfo"]
    session.permanent = True
    session["user"] = {
        "sub": info["sub"],
        "email": info.get("email"),
        "name": info.get("name"),
        "picture": info.get("picture"),
    }
    return redirect(url_for("login"))

@app.route("/diastema-cohaerens/logout")
def logout():
    session.pop("user", None)
    return redirect(url_for("login"))

from pathlib import Path


@app.route("/download",  methods=["GET", "POST"])
def download():
    if request.method == "POST":
        return send_file(
        "download/installer.txt",
        as_attachment=True
        )
    return render_template(
        "download.html",
        title="DOWNLOAD",
        year=datetime.now().year
    )
@app.route("/check_methodology", methods=["POST"])
def check_methodology():

    data = request.get_json(silent=True)

    if not isinstance(data, dict) or "obsid" not in data:
        return {"error": "Invalid or missing obsid"}, 400

    obsid = str(data["obsid"])

    conn = mysql.connector.connect(
        host="jazex007.mysql.pythonanywhere-services.com",
        user="jazex007",
        password=os.environ["DB_PASSWORD"],
        database="jazex007$NUMT"
    )

    cursor = conn.cursor(dictionary=True)

    try:
        cursor.execute(
            "SELECT methodology FROM observations WHERE id = %s",
            (obsid,)
        )

        result = cursor.fetchone()

        if result is None:
            return {"error": "Observation not found"}, 404

        return {
            "message": "success",
            "methodology": result["methodology"]
        }, 200

    finally:
        cursor.close()
        conn.close()


@app.route("/get_observation", methods=["POST"])
def get_observation():

    data = request.get_json(silent=True)

    if not isinstance(data, dict) or "obsid" not in data:
        return {"error": "Invalid or missing obsid"}, 400

    obsid = str(data["obsid"])

    conn = mysql.connector.connect(
        host="jazex007.mysql.pythonanywhere-services.com",
        user="jazex007",
        password=os.environ["DB_PASSWORD"],
        database="jazex007$NUMT"
    )

    cursor = conn.cursor(dictionary=True)

    try:
        cursor.execute(
            "SELECT url, methodology FROM observations WHERE id = %s",
            (obsid,)
        )

        result = cursor.fetchone()

        if result is None:
            return {"error": "Observation not found"}, 404

        return {
            "message": "success",
            "url": result["url"],
            "methodology": result["methodology"]
        }, 200

    finally:
        cursor.close()
        conn.close()

@app.route("/add_observation_HL", methods=["POST"])
def add_observation_HL():

    data = request.get_json(silent=True)

    if not data or not isinstance(data, dict):
        return jsonify({"error": "Invalid JSON"}), 400

    url = data.get("url")
    methodology = data.get("methodology")

    if not url or not methodology:
        return jsonify({
            "error": "url and methodology are required"
        }), 400

    conn = mysql.connector.connect(
        host="jazex007.mysql.pythonanywhere-services.com",
        user="jazex007",
        password=os.environ["DB_PASSWORD"],
        database="jazex007$NUMT"
    )

    cursor = conn.cursor()

    try:
        today = datetime.now(ZoneInfo("Europe/Bratislava")).date()

        cursor.execute("""
            INSERT INTO observation_counter
            (observation_date, last_number)
            VALUES (%s, 0)
            ON DUPLICATE KEY UPDATE last_number = last_number + 1
        """, (today,))

        cursor.execute("""
            SELECT last_number FROM observation_counter
            WHERE observation_date = %s
        """, (today,))

        number = cursor.fetchone()[0]
        obsid = str(number) + today.strftime("%d%m%Y")

        cursor.execute("""
            INSERT INTO observations (id, url, methodology)
            VALUES (%s, %s, %s)
        """, (obsid, url, methodology))

        conn.commit()

        return jsonify({
            "success": True,
            "id": obsid
        }), 201

    except mysql.connector.Error:
        conn.rollback()
        app.logger.exception("Failed to create observation")

        return jsonify({
            "error": "Database error"
        }), 500

    finally:
        cursor.close()
        conn.close()

@app.route("/add_observation", methods=["GET", "POST"])
def add_observation():

    if request.method == "GET":
        return render_template("add_observation.html")

    url = request.form["url"]
    methodology = request.form["methodology"]

    conn = mysql.connector.connect(
        host="jazex007.mysql.pythonanywhere-services.com",
        user="jazex007",
        password=os.environ["DB_PASSWORD"],
        database="jazex007$NUMT"
    )

    cursor = conn.cursor()

    try:
        today = datetime.now(ZoneInfo("Europe/Bratislava")).date()

        cursor.execute("""
            INSERT INTO observation_counter
            (observation_date, last_number)
            VALUES (%s, 0)
            ON DUPLICATE KEY UPDATE last_number = last_number + 1
        """, (today,))

        cursor.execute(
            "SELECT last_number FROM observation_counter WHERE observation_date = %s",
            (today,)
        )

        number = cursor.fetchone()[0]
        obsid = str(number) + today.strftime("%d%m%Y")

        cursor.execute(
            "INSERT INTO observations (id, url, methodology) VALUES (%s, %s, %s)",
            (obsid, url, methodology)
        )

        conn.commit()

        return "Observation created. ID: " + obsid

    finally:
        cursor.close()
        conn.close()

@app.route("/add_methodology", methods=["GET", "POST"])
def add_methodology():

    if request.method == "GET":
        return render_template("add_methodology.html")

    name = request.form["name"]
    url = request.form["url"]

    conn = mysql.connector.connect(
        host="jazex007.mysql.pythonanywhere-services.com",
        user="jazex007",
        password=os.environ["DB_PASSWORD"],
        database="jazex007$NUMT"
    )

    cursor = conn.cursor()

    try:
        cursor.execute(
            "INSERT INTO methodologies (name, url) VALUES (%s, %s)",
            (name, url)
        )

        conn.commit()

        return "Methodology created: " + name

    except mysql.connector.IntegrityError:
        return "Methodology already exists", 409

    finally:
        cursor.close()
        conn.close()

@app.route("/get_methodology", methods=["POST"])
def get_methodology():

    data = request.get_json(silent=True)

    if not isinstance(data, dict) or "name" not in data:
        return {"error": "Missing methodology name"}, 400

    name = data["name"]

    conn = mysql.connector.connect(
        host="jazex007.mysql.pythonanywhere-services.com",
        user="jazex007",
        password=os.environ["DB_PASSWORD"],
        database="jazex007$NUMT"
    )

    cursor = conn.cursor(dictionary=True)

    try:
        cursor.execute(
            "SELECT name, url FROM methodologies WHERE name = %s",
            (name,)
        )

        result = cursor.fetchone()

        if result is None:
            return {"error": "Methodology not found"}, 404

        return {"url": result["url"],}, 200

    finally:
        cursor.close()
        conn.close()










