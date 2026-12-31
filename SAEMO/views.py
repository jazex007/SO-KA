"""
Routes and views for the flask application.
"""
from datetime import datetime, timedelta
import os
import json
import traceback
import requests

from pathlib import Path
from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, session, jsonify
import mysql.connector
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
@app.route("/SAEMO")
def home():
    return render_template("index.html", title="DOMOV", year=datetime.now().year)

@app.route("/SAEMO/Prihlásenie")
def login():
    user = session.get("user")
    return render_template(
        "login.html",
        title="Prihlásenie",
        status="logged" if user else "nonlogged",
        user=user,
    )

@app.route("/SAEMO/login/google")
def google_login():
    redirect_uri = url_for("google_auth", _external=True)
    return oauth.google.authorize_redirect(redirect_uri)

@app.route("/SAEMO/auth")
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

@app.route("/SAEMO/logout")
def logout():
    session.pop("user", None)
    return redirect(url_for("login"))

@app.route("/SAEMO/Rozvrh", methods=["GET", "POST"])
def NÚMT_schedule_view():
    return get_current_schedule_json()

def SAEMO_observation_register(methodology, creator, bookmark):

    response = requests.post(
        "https://www.diastema-cohaerens.sk/add_observation_HL",
        json={
            "url": "https://www.saemo.sk/SAEMO/getobs",
            "methodology": methodology
        },
        timeout=30
    )

    response.raise_for_status()

    obsid = int(response.json()["id"])



    conn = mysql.connector.connect(
        host="jazex007.mysql.pythonanywhere-services.com",
        user="jazex007",
        password=os.environ["DB_PASSWORD"],
        database="jazex007$NUMT"
    )

    cursor = conn.cursor()

    cursor.execute(
        "INSERT INTO OBSERVATIONSnCREATORS (id, name, bookmark) VALUES (%s, %s, %s)",
        (obsid, creator, bookmark)
    )

    conn.commit()
    cursor.close()
    conn.close()

    return obsid, bookmark

@app.route("/SAEMO/Moje_merania", methods=["GET", "POST"])
def SAEMO_viewmyobs():
    user = session.get("user", {}).get("email")
    conn = mysql.connector.connect(
        host="jazex007.mysql.pythonanywhere-services.com",
        user="jazex007",
        password=os.environ["DB_PASSWORD"],
        database="jazex007$NUMT"
    )

    cursor = conn.cursor(dictionary=True)

    cursor.execute(
        "SELECT * FROM OBSERVATIONSnCREATORS WHERE name = %s",
        (user,)
    )


    myobs = cursor.fetchall()


    cursor.close()
    conn.close()
    return render_template(
        "Myobs.html",
        title="Zobrazenie merania",
        myobs=myobs,
        user = user,
    )
def checkobs(obsid):




    if not obsid or not obsid.isascii() or not obsid.isalnum():
        return 404

    path = f"/home/jazex007/NUMT-SAEMO/NUMT-SAEMO/NUMT_SAEMO/observations/{obsid}.txt"

    if not os.path.isfile(path):
        return  404

    return 200
@app.route("/SAEMO/odovzdanie", methods=["POST"])
def SAEMO_observation_retrieval():
    obsdir = "/home/jazex007/NUMT-SAEMO/NUMT-SAEMO/NUMT_SAEMO/observations"
    data = request.get_json(silent=True)

    if data is None:
        return jsonify({"error": "Invalid or missing JSON"}), 400

    obsid = data["oid"]

    if checkobs(obsid) == 404:
        return jsonify({"error": "Observation not found"}), 404

    recid = data["rid"]
    observation = [data["voltages"], data["gps"], data["radec"]]

    folder = os.path.join(obsdir, str(obsid))

    if not os.path.exists(folder):
        return 404

    file_path = os.path.join(folder, f"{recid}.json")

    with open(file_path, "w") as f:
        json.dump(observation, f, indent=4)

    return jsonify({
        "status": "success",
        "id": obsid
    }), 200
def create_obsfolder(obsid):
    obsdir = "/home/jazex007/NUMT-SAEMO/NUMT-SAEMO/NUMT_SAEMO/observations"
    folder = os.path.join(obsdir, str(obsid))
    if not os.path.exists(folder):
         os.makedirs(folder, exist_ok=True)

    return 200

@app.route("/SAEMO/Rozvrh/Vytváranie", methods=["GET", "POST"])
@login_required
def NÚMT_schedule_create():
    creator = session["user"]["email"]
    now = datetime.now()
    days_until_next_monday = (7 - now.weekday()) % 7 or 7
    nextstart = (now + timedelta(days=days_until_next_monday)).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    lastofnext = nextstart + timedelta(days=7)
    user = session.get("user", {}).get("email")

    conn = mysql.connector.connect(
        host="jazex007.mysql.pythonanywhere-services.com",
        user="jazex007",
        password=os.environ["DB_PASSWORD"],
        database="jazex007$NUMT"
    )

    cursor = conn.cursor(dictionary=True)

    cursor.execute(
        "SELECT credit FROM users WHERE email = %s",
        (user,)
    )

    result = cursor.fetchone()
    credit = result["credit"] if result else 0

    cursor.close()
    conn.close()
    if request.method == "POST":

                name = request.form.get("name")
                f = request.form.get("frequency")
                RA = request.form.get("RA")
                declination = request.form.get("declination")
                timewhen = request.form.get("timewhen")
                timehowlong = request.form.get("timehowlong")
                methodology = request.form.get("methodology")
                try:
                    dt = datetime.fromisoformat(timewhen)
                except (TypeError, ValueError):
                    return "Invalid datetime", 400
                if not (nextstart <= dt < lastofnext):
                    return "Selected time must be in next week", 400
                weektime = int((dt - nextstart).total_seconds())
                obsid, bookmark = SAEMO_observation_register(methodology, creator, name)
                insert_schedule(
                    name, f, RA, declination,
                    timewhen, timehowlong, weektime, obsid, methodology, creator
                )
                create_obsfolder(obsid)
                return redirect(url_for("NÚMT_schedule_view_gui"))


    return render_template(
        "SAEMO_schedule-create.html",
        title="Vytváranie merania",
        credit = credit,
        min_dt=nextstart.strftime("%Y-%m-%dT%H:%M"),
        max_dt=lastofnext.strftime("%Y-%m-%dT%H:%M"),
    )

@app.route("/SAEMO/Rozvrh/Zobrazenie", methods=["GET", "POST"])
def NÚMT_schedule_view_gui():
    return render_template(
        "SAEMO_schedule-view.html",
        title="Zobrazenie merania",
        schedule=get_schedule(),
    )
@app.route("/SAEMO/correlator", methods=["GET", "POST"])
def correlator():


    return render_template(
        "CORRELATOR.html",

    )
@app.route("/SAEMO/Cinterface", methods=["POST"])
def SAEMO_correlator_interface():

    data = request.get_json(silent=True)

    if data is None:
        return {"error": "Invalid or missing JSON"}, 400


    return {
        "status": "success",
        "data": data
    }, 200




def get_file(path):
    with open(path, "r", encoding="utf-8") as file:
        return file.read()

@app.route("/SAEMO/getobs", methods=["POST"])
def SAEMO_getobs():
    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return {"error": "Invalid or missing JSON"}, 400

    obsid = str(data.get("obsid", ""))

    if not obsid or not obsid.isascii() or not obsid.isalnum():
        return {"error": "Invalid obsid"}, 400

    path = Path(
        f"/home/jazex007/NUMT-SAEMO/NUMT-SAEMO/NUMT_SAEMO/observations/{obsid}"
    )

    if not path.is_dir():
        return {"error": "Directory not found"}, 404

    files = {}

    for file in sorted(path.glob("*.txt")):
        if file.is_file():
            files[file.name] = get_file(str(file))

    return {
        "message": "Ďakujeme že využívate prostredie SAEMO.",
        "content": files
    }, 200
@app.route("/SAEMO/getmethodology", methods=["POST"])
def SAEMO_methodology():
    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return {"error": "Invalid or missing JSON"}, 400

    name = str(data.get("name", ""))

    if not name or not name.isascii() or not name.isalnum():
        return {"error": "Invalid name"}, 400

    path = f"/home/jazex007/NUMT-SAEMO/NUMT-SAEMO/NUMT_SAEMO/methodologies/{name}.py"

    if not os.path.isfile(path):
        return {"error": "File not found"}, 404

    return {
    "message": "Ďakujeme že využívate prostredie SAEMO.",
    "content": get_file(path)
        }, 200

@app.route("/NÚMT")
def NÚMT():
    return render_template("NÚMT.html", title="NÚMT", year=datetime.now().year)

@app.route("/NÚMT/Vyhľadávanie", methods=["GET", "POST"])
def NÚMT_search():
    name = None
    if session.get("subject") is not None:
        name = get_athing("objects", session.get("subject"), "name")
    if request.method == "POST":
        session["subject"] = request.form.get("subject")
        name = get_athing("objects", session.get("subject"), "name")
    return render_template(
        "NÚMT_search.html",
        title="NÚMT-Vyhľadávanie",
        year=datetime.now().year,
        subject=session.get("subject"),
        text=name,
    )

@app.route("/NÚMT/Popis")
def RESULT_description():
    return render_template(
        "NÚMT_result.html",
        title="NÚMT-Vyhľadávanie",
        year=datetime.now().year,
        subject=session.get("subject"),
        searchtype="ZOBRAZUJE SA POPIS",
        text=get_athing("objects", session.get("subject"), "description"),
    )

@app.route("/NÚMT/Vlastnosti")
def RESULT_parameters():
    return render_template(
        "NÚMT_result.html",
        title="NÚMT-Vyhľadávanie",
        year=datetime.now().year,
        subject=session.get("subject"),
        searchtype="ZOBRAZUJÚ SA VLASTNOSTI",
        text=get_athing("objects", session.get("subject"), "description"),
    )

@app.route("/NÚMT/Merania")
def RESULT_measurements():
    return render_template(
        "NÚMT_result.html",
        title="NÚMT-Vyhľadávanie",
        year=datetime.now().year,
        subject=session.get("subject"),
        searchtype="ZOBRAZUJÚ SA MERANIA",
        image=get_athing("objects", session.get("subject"), "description"),
    )
