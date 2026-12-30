import os

import requests

ZENDESK = "https://acme.zendesk.com/api/v2"

token = requests.post(
    "https://acme.zendesk.com/oauth/tokens",
    json={
        "grant_type": "client_credentials",
        "client_id": os.environ["ZENDESK_CLIENT_ID"],
        "client_secret": os.environ["ZENDESK_CLIENT_SECRET"],
        "scope": "users:read",
    },
    timeout=30,
).json()["access_token"]

headers = {"Authorization": f"Bearer {token}"}
users = requests.get(f"{ZENDESK}/users.json", headers=headers, timeout=30).json()["users"]
tokens = requests.get(f"{ZENDESK}/oauth/tokens.json", headers=headers, timeout=30).json()
