<?php

use Zendesk\API\HttpClient as ZendeskAPI;

$client = new ZendeskAPI('acme');
$client->setAuth('oauth', ['token' => getenv('ZENDESK_OAUTH_ACCESS_TOKEN')]);

$tickets = $client->tickets()->findAll();
