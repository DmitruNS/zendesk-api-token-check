package main

import (
	"context"
	"os"

	"github.com/nukosuke/go-zendesk/zendesk"
)

func main() {
	client, _ := zendesk.NewClient(nil)
	_ = client.SetSubdomain("acme")
	client.SetCredential(zendesk.NewBearerTokenCredential(os.Getenv("ZENDESK_OAUTH_ACCESS_TOKEN")))
	_, _, _ = client.GetTickets(context.Background(), nil)
}
