<?php

use Zendesk\API\HttpClient as ZendeskAPI;

$client = new ZendeskAPI('acme');
$client->setAuth('basic', ['username' => getenv('ZENDESK_EMAIL'), 'token' => getenv('ZENDESK_API_TOKEN')]);

$tickets = $client->tickets()->findAll();
