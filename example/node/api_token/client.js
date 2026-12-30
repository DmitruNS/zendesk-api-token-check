const zendesk = require('node-zendesk');

const client = zendesk.createClient({
  username: process.env.ZENDESK_EMAIL,
  token: process.env.ZENDESK_API_TOKEN,
  subdomain: 'acme',
});

module.exports = client;
