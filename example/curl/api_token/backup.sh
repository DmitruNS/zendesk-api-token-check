#!/bin/sh
set -eu
curl -sf -u "$ZENDESK_EMAIL/token:$ZENDESK_API_TOKEN" \
  "https://acme.zendesk.com/api/v2/incremental/tickets/cursor.json?start_time=0" > tickets.json
