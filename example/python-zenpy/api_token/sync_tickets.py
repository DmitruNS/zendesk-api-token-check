import os

from zenpy import Zenpy

zenpy_client = Zenpy(
    subdomain="acme",
    email=os.environ["ZENDESK_EMAIL"],
    token=os.environ["ZENDESK_API_TOKEN"],
)

for ticket in zenpy_client.search(type="ticket", status="open"):
    print(ticket.id, ticket.subject)
