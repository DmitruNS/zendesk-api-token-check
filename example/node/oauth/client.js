const zendesk = require('node-zendesk');

const client = zendesk.createClient({
  token: process.env.ZENDESK_OAUTH_ACCESS_TOKEN,
  oauth: true,
  subdomain: 'acme',
});

module.exports = client;
