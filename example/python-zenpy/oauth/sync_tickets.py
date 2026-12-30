import os

import requests
from zenpy import Zenpy

resp = requests.post(
    "https://acme.zendesk.com/oauth/tokens",
    json={
        "grant_type": "client_credentials",
        "client_id": os.environ["ZENDESK_CLIENT_ID"],
        "client_secret": os.environ["ZENDESK_CLIENT_SECRET"],
        "scope": "read write",
    },
    timeout=30,
)
resp.raise_for_status()

zenpy_client = Zenpy(subdomain="acme", oauth_token=resp.json()["access_token"])

for ticket in zenpy_client.search(type="ticket", status="open"):
    print(ticket.id, ticket.subject)
