import json
import os
import uuid
from functools import wraps

from flask import Flask, render_template, request, redirect, url_for, session, jsonify, abort
from langgraph.types import Command

from config import Config
from graph import build_graph
from store import UserStore, SessionStore

app = Flask(__name__)
app.secret_key = Config.SECRET_KEY

graph = build_graph()
user_store = UserStore(Config)
session_store = SessionStore(Config)

with open(Config.MESSAGES_FILE, "r", encoding="utf-8") as f:
    SUPPORTIVE_MESSAGES = json.load(f)


# ------------------------------------------------------------------ #
# Auth helpers
# ------------------------------------------------------------------ #
def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if "user_id" not in session:
            return redirect(url_for("welcome"))
        return view(*args, **kwargs)
    return wrapped


def admin_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("is_admin"):
            return redirect(url_for("admin_login"))
        return view(*args, **kwargs)
    return wrapped


def supportive_message(verdict: str) -> str:
    return SUPPORTIVE_MESSAGES.get(verdict, "Thank you for taking a moment for yourself today.")


# ------------------------------------------------------------------ #
# Visitor-facing pages
# ------------------------------------------------------------------ #
@app.route("/")
def welcome():
    if "user_id" in session:
        return redirect(url_for("home"))
    return render_template("welcome.html")


@app.route("/start", methods=["POST"])
def start():
    display_name = request.form.get("display_name", "").strip()
    if not display_name:
        return redirect(url_for("welcome"))

    user = user_store.get_or_create(display_name)
    session["user_id"] = user["user_id"]
    session["display_name"] = user["display_name"]
    return redirect(url_for("home"))


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("welcome"))


@app.route("/home")
@login_required
def home():
    past = session_store.for_user(session["user_id"])
    return render_template("home.html", display_name=session["display_name"], past_sessions=past)


@app.route("/chat")
@login_required
def chat():
    return render_template("chat.html", total=Config.QUESTIONS_PER_SESSION)


@app.route("/calm")
@login_required
def calm():
    return render_template("calm.html")


# ------------------------------------------------------------------ #
# Chat API (drives the LangGraph interviewer/evaluator flow)
# ------------------------------------------------------------------ #
@app.route("/api/session/start", methods=["POST"])
@login_required
def api_session_start():
    session_id = str(uuid.uuid4())
    thread_config = {"configurable": {"thread_id": session_id}}

    result = graph.invoke(
        {"question_count": 0, "user_responses": [], "messages": []}, config=thread_config
    )

    session_store.create(session_id, session["user_id"], session["display_name"])
    question = result["__interrupt__"][0].value

    return jsonify({"session_id": session_id, "question": question, "question_number": 1})


@app.route("/api/session/<session_id>/answer", methods=["POST"])
@login_required
def api_session_answer(session_id):
    record = session_store.get(session_id)
    if record is None or record["user_id"] != session["user_id"]:
        abort(404)

    body = request.get_json() or {}
    question = body.get("question", "")
    answer = body.get("answer", "").strip()
    if not answer:
        return jsonify({"error": "Please share an answer before continuing."}), 400

    session_store.add_turn(session_id, question, answer)

    thread_config = {"configurable": {"thread_id": session_id}}
    result = graph.invoke(Command(resume=answer), config=thread_config)

    if "__interrupt__" in result:
        next_question = result["__interrupt__"][0].value
        return jsonify(
            {
                "complete": False,
                "question": next_question,
                "question_number": result.get("question_count", 0) + 1,
            }
        )

    verdict = result.get("final_assessment", "Happy")
    message = supportive_message(verdict)
    session_store.complete(session_id, verdict, message)

    return jsonify({"complete": True, "verdict": verdict, "message": message})


# ------------------------------------------------------------------ #
# Admin dashboard
# ------------------------------------------------------------------ #
@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    error = None
    if request.method == "POST":
        username = request.form.get("username", "")
        password = request.form.get("password", "")
        if username == Config.ADMIN_USERNAME and password == Config.ADMIN_PASSWORD:
            session["is_admin"] = True
            return redirect(url_for("admin_dashboard"))
        error = "Incorrect username or password."
    return render_template("admin_login.html", error=error)


@app.route("/admin/logout")
def admin_logout():
    session.pop("is_admin", None)
    return redirect(url_for("admin_login"))


@app.route("/admin")
@admin_required
def admin_dashboard():
    sessions = session_store.all_sessions()
    users = user_store.all_users()
    return render_template("admin_dashboard.html", sessions=sessions, users=users)


@app.route("/admin/session/<session_id>")
@admin_required
def admin_session_detail(session_id):
    record = session_store.get(session_id)
    if record is None:
        abort(404)
    return render_template("admin_session.html", record=record)


if __name__ == "__main__":
    os.makedirs(Config.DATA_DIR, exist_ok=True)
    app.run(host="0.0.0.0", port=5050, debug=True)
