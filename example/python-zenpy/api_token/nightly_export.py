import json

from zenpy import Zenpy

with open("settings.json") as fh:
    settings = json.load(fh)

creds = {
    "subdomain": settings["subdomain"],
    "email": settings["email"],
    "token": settings["zendesk_token"],
}
client = Zenpy(**creds)
