import os

import requests

ZENDESK = "https://acme.zendesk.com/api/v2"
email = os.environ["ZENDESK_EMAIL"]
api_token = os.environ["ZENDESK_API_TOKEN"]

session = requests.Session()
session.auth = (f"{email}/token", api_token)

users = session.get(f"{ZENDESK}/users.json", timeout=30).json()["users"]
