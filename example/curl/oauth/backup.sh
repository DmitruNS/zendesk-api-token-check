#!/bin/sh
set -eu
curl -sf -H "Authorization: Bearer $ZENDESK_OAUTH_ACCESS_TOKEN" \
  "https://acme.zendesk.com/api/v2/incremental/tickets/cursor.json?start_time=0" > tickets.json
