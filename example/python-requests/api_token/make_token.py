import os

import requests

# Older Zendesk setup script: creates an OAuth token for a client.
resp = requests.post(
    "https://acme.zendesk.com/api/v2/oauth/tokens.json",
    auth=(os.environ["ZENDESK_EMAIL"] + "/token", os.environ["ZENDESK_API_TOKEN"]),
    json={"token": {"client_id": 223443, "scopes": ["read"]}},
    timeout=30,
)
