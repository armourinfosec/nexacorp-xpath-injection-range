<?php

declare(strict_types=1);

// API-02 · Documents XML API (api.documents_search) and the hardened parser.

use NexaCorp\Intranet\Labs\DocumentApi;
use NexaCorp\Intranet\Parser;
use NexaCorp\Intranet\Server;
use NexaCorp\Intranet\XmlRejected;
use NexaCorp\Intranet\XPathQuote;

const API_EXPLOIT = '<documentSearch><keywords>x&apos;) &#111;r (@classification=&apos;restricted</keywords>'
    . '<classification>internal</classification></documentSearch>';

test('API-02 parity: legitimate requests get identical XML in both modes', function (): void {
    $vulnerable = seeded('vulnerable');
    $secure = seeded('secure');
    $bodies = [api_body('policy'), api_body('policy', 'public'), api_body('minutes'), api_body(''),
        '<?xml version="1.0" encoding="UTF-8"?>' . "\n" . api_body('security'),
        '<documentSearch><classification>internal</classification><keywords>guide</keywords></documentSearch>',
        api_body('&#112;olicy')];
    foreach ($bodies as $body) {
        $v = op($vulnerable, 'api.documents_search', ['body' => $body, 'clearance' => 'internal']);
        $s = op($secure, 'api.documents_search', ['body' => $body, 'clearance' => 'internal']);
        same(comparable($v), comparable($s), 'identical reply to ' . $body);
        same(200, $s['result']['status'], 'status 200 for ' . $body);
        same('application/xml', $s['result']['content_type'], 'content type');
    }
    $reply = api_reply(op($secure, 'api.documents_search', ['body' => api_body('policy'), 'clearance' => 'internal'])['result']);
    check(count($reply['ids']) > 3, 'policy search returns documents');
    same(['internal'], array_values(array_unique($reply['classifications'])), 'only the requested classification');
    check(str_contains($reply['body'], '<documentSearchResponse count="' . count($reply['ids']) . '">'), 'count attribute');
    $first = Parser::parse($reply['body'])->getElementsByTagName('document')->item(0);
    $fields = [];
    foreach ($first->childNodes as $child) {
        $fields[] = $child->nodeName;
    }
    same(['title', 'owner', 'updated', 'summary'], $fields, 'document fields');
});

test('API-02 exploit: character references pass the inspection in vulnerable mode', function (): void {
    $server = seeded('vulnerable');
    $r = op($server, 'api.documents_search', ['body' => API_EXPLOIT, 'clearance' => 'internal']);
    $reply = api_reply($r['result']);
    same(200, $reply['status'], 'status');
    check(in_array('DOC-2026-0203', $reply['ids'], true), 'the restricted legal hold notice is returned');
    same(12, count(array_keys($reply['classifications'], 'restricted', true)), 'all twelve restricted documents');
    same($reply['ids'], $r['meta']['selected'], 'meta.selected = ids returned');
    same("/registry/document[@classification='internal' and contains(keywords,'x') or (@classification='restricted')]",
        $r['meta']['expression'], 'evaluated expression');

    $raw = api_reply(op($server, 'api.documents_search', ['body' => api_body("x') or ('1'='1"), 'clearance' => 'internal'])['result']);
    same([400, 'request-rejected'], [$raw['status'], $raw['code']], 'raw quote rejected');
    check(str_contains($raw['body'], 'The request contains characters or words that are not allowed.'), 'rejection message');
    $words = op($server, 'api.documents_search', ['body' => api_body('x OR y'), 'clearance' => 'internal']);
    same(['request-rejected', 'bad_request'], [api_reply($words['result'])['code'], $words['meta']['error_kind']],
        'raw boolean keyword rejected');
    $restricted = api_reply(op($server, 'api.documents_search',
        ['body' => api_body('legal', 'restricted'), 'clearance' => 'internal'])['result']);
    same([400, 'invalid-request'], [$restricted['status'], $restricted['code']], 'restricted classification refused');
    $failed = op($server, 'api.documents_search', ['body' => api_body('x&apos;)]'), 'clearance' => 'internal']);
    same([400, 'query-failed', 'query_error'], [api_reply($failed['result'])['status'], api_reply($failed['result'])['code'],
        $failed['meta']['error_kind']], 'broken expression');
});

test('API-02 exploit fails in secure mode (XSD, quote() literals, clearance in code)', function (): void {
    $server = seeded('secure');
    $r = op($server, 'api.documents_search', ['body' => API_EXPLOIT, 'clearance' => 'internal']);
    $reply = api_reply($r['result']);
    same([200, []], [$reply['status'], $reply['ids']], 'the decoded payload is only a search string');
    check(!str_contains($reply['body'], 'restricted'), 'nothing restricted in the reply');
    check(str_contains($r['meta']['expression'], XPathQuote::literal("x') or (@classification='restricted")), 'quoted literal');
    $refused = [
        'restricted classification' => api_body('legal', 'restricted'),
        'keywords over 100' => api_body(str_repeat('a', 101)),
        'missing classification' => '<documentSearch><keywords>x</keywords></documentSearch>',
        'wrong root' => '<search><keywords>x</keywords><classification>internal</classification></search>',
        'extra element' => '<documentSearch><keywords>x</keywords><classification>internal</classification><x/></documentSearch>',
    ];
    foreach ($refused as $name => $body) {
        $rejected = api_reply(op($server, 'api.documents_search', ['body' => $body, 'clearance' => 'internal'])['result']);
        same([400, 'invalid-request'], [$rejected['status'], $rejected['code']], "schema refuses: $name");
    }
    $public = api_reply(op($server, 'api.documents_search', ['body' => api_body('policy'), 'clearance' => 'public'])['result']);
    same([200, []], [$public['status'], $public['ids']], 'internal documents removed for a public caller');
    $long = api_reply(op($server, 'api.documents_search',
        ['body' => api_body(str_repeat('a', 100)), 'clearance' => 'internal'])['result']);
    same(200, $long['status'], '100 characters of keywords are fine');
});
