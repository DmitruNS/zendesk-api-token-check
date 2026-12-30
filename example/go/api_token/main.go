package main

import (
	"context"
	"os"

	"github.com/nukosuke/go-zendesk/zendesk"
)

func main() {
	client, _ := zendesk.NewClient(nil)
	_ = client.SetSubdomain("acme")
	client.SetCredential(zendesk.NewAPITokenCredential(os.Getenv("ZENDESK_EMAIL"), os.Getenv("ZENDESK_API_TOKEN")))
	_, _, _ = client.GetTickets(context.Background(), nil)
}
