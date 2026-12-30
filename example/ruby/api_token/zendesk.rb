require "zendesk_api"

ZENDESK = ZendeskAPI::Client.new do |config|
  config.url = "https://acme.zendesk.com/api/v2"
  config.username = ENV.fetch("ZENDESK_EMAIL")
  config.token = ENV.fetch("ZENDESK_API_TOKEN")
  config.retry = true
end
