const client = ZAFClient.init();

async function loadOrders(requesterId) {
  return client.request({
    url: `/api/v2/users/${requesterId}/tickets/requested.json`,
    headers: { Authorization: 'Basic {{setting.agent_email}}/token:{{setting.api_token}}' },
    secure: true,
  });
}
