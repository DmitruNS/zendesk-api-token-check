import { createClient } from 'node-zendesk';

const options = {
  username: process.env.ZENDESK_EMAIL as string,
  token: process.env.ZENDESK_API_TOKEN as string,
  subdomain: 'acme',
};

export const support = createClient(options);
