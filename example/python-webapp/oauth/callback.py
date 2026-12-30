import os

import requests
from flask import Flask, request, session

app = Flask(__name__)
TOKEN_URL = "https://acme.zendesk.com/oauth/tokens"


def _save(payload):
    session["zendesk_access"] = payload["access_token"]
    session["zendesk_refresh"] = payload["refresh_token"]


@app.route("/zendesk/callback")
def zendesk_callback():
    resp = requests.post(TOKEN_URL, json={
        "grant_type": "authorization_code",
        "code": request.args["code"],
        "client_id": os.environ["ZENDESK_CLIENT_ID"],
        "client_secret": os.environ["ZENDESK_CLIENT_SECRET"],
        "redirect_uri": "https://app.example.com/zendesk/callback",
        "scope": "read",
    }, timeout=30)
    _save(resp.json())
    return "connected"


def renew():
    resp = requests.post(TOKEN_URL, json={
        "grant_type": "refresh_token",
        "refresh_token": session["zendesk_refresh"],
        "client_id": os.environ["ZENDESK_CLIENT_ID"],
        "client_secret": os.environ["ZENDESK_CLIENT_SECRET"],
    }, timeout=30)
    _save(resp.json())
