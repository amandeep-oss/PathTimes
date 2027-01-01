import os

from flask import Flask, abort, request

from src.http_handler import summarize_http
from src.cache_view import view_cache_http
from src.pro_worker import summarize_pro_worker

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 16384


@app.before_request
def restrict_routes():
    # The Android-facing service must never expose worker or cache administration.
    role = os.getenv("SERVICE_ROLE", "api")
    allowed = {
        "api": {"health", "summarize_route"},
        "worker": {"health", "pro_worker_route", "cache_route"},
    }
    if request.endpoint not in allowed.get(role, set()):
        abort(404)


@app.route("/summarize", methods=["GET", "POST"])
def summarize_route():
    return summarize_http(request)


@app.route("/pro-worker", methods=["POST"])
def pro_worker_route():
    return summarize_pro_worker(request)


@app.route("/cache", methods=["GET", "POST"])
def cache_route():
    return view_cache_http(request)


@app.route("/")
def health():
    return {"status": "ok"}
