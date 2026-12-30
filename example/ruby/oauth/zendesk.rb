require "zendesk_api"

ZENDESK = ZendeskAPI::Client.new do |config|
  config.url = "https://acme.zendesk.com/api/v2"
  config.access_token = ENV.fetch("ZENDESK_OAUTH_ACCESS_TOKEN")
  config.retry = true
end
