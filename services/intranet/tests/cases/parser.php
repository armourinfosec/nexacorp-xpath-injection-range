<?php

declare(strict_types=1);

// Hardened parser (PLAN §7): the probe set, refused in both modes with no file content in any reply.

use NexaCorp\Intranet\Labs\DocumentApi;
use NexaCorp\Intranet\Parser;
use NexaCorp\Intranet\Server;
use NexaCorp\Intranet\XmlRejected;

/** @return array<string, array{0: string, 1: string}> name => [payload, expected rejection reason] */
function parser_probes(): array
{
    $local = 'file://' . '/etc/hostname';
    $passwd = 'file://' . '/etc/passwd';
    $search = '<documentSearch><keywords>x</keywords><classification>internal</classification></documentSearch>';
    $tail = '<documentSearch><keywords>&e;</keywords><classification>internal</classification></documentSearch>';
    $laughs = '<?xml version="1.0"?><!DOCTYPE documentSearch [<!ENTITY l0 "ha">';
    for ($i = 1; $i <= 9; $i++) {
        $laughs .= "<!ENTITY l$i \"" . str_repeat('&l' . ($i - 1) . ';', 10) . '">';
    }
    $laughs .= ']><documentSearch><keywords>&l9;</keywords><classification>internal</classification></documentSearch>';
    $wide = "\xFF\xFE" . mb_convert_encoding('<?xml version="1.0" encoding="UTF-16"?><!DOCTYPE documentSearch '
        . '[<!ENTITY e SYSTEM "' . $local . '">]>' . $tail, 'UTF-16LE', 'UTF-8');
    return [
        'external general entity' => ['<?xml version="1.0"?><!DOCTYPE documentSearch [<!ENTITY e SYSTEM "' . $local
            . '">]>' . $tail, Parser::REJECT_DOCTYPE],
        'external entity to the passwd file' => ['<!DOCTYPE documentSearch [<!ENTITY e SYSTEM "' . $passwd . '">]>'
            . $tail, Parser::REJECT_DOCTYPE],
        'external parameter entity' => ['<!DOCTYPE documentSearch [<!ENTITY % p SYSTEM "' . $local . '"> %p;]>'
            . $search, Parser::REJECT_DOCTYPE],
        'external DTD' => ['<!DOCTYPE documentSearch SYSTEM "' . $local . '">' . $search, Parser::REJECT_DOCTYPE],
        'http DTD to the gateway' => ['<!DOCTYPE documentSearch SYSTEM "http://gateway:8080/nexacorp.dtd">' . $search,
            Parser::REJECT_DOCTYPE],
        'billion laughs' => [$laughs, Parser::REJECT_DOCTYPE],
        'lower-case doctype' => ['<!doctype documentSearch>' . $search, Parser::REJECT_DOCTYPE],
        'XInclude' => ['<documentSearch xmlns:xi="http://www.w3.org/2001/XInclude"><keywords><xi:include href="'
            . $local . '" parse="text"/></keywords><classification>internal</classification></documentSearch>',
            Parser::REJECT_XINCLUDE],
        'UTF-16 doctype' => [$wide, Parser::REJECT_ENCODING],
        'UTF-7 declaration' => ['<?xml version="1.0" encoding="UTF-7"?>+ADw-+ACE-DOCTYPE documentSearch' . $search,
            Parser::REJECT_ENCODING],
        'oversized body' => ['<documentSearch><keywords>' . str_repeat('a', 70000) . '</keywords><classification>'
            . 'internal</classification></documentSearch>', Parser::REJECT_TOO_LARGE],
    ];
}

test('parser: well-formed requests parse, the probe set is refused with a reason', function (): void {
    same('documentSearch', Parser::parse(api_body('policy'))->documentElement->nodeName, 'root element');
    $decoded = Parser::parse(api_body('x&apos;) &#111;r (y'));
    same("x') or (y", $decoded->documentElement->firstChild->textContent,
        'predefined entities and character references decode without a DTD');
    $cases = parser_probes() + ['malformed' => ['<documentSearch>', Parser::REJECT_MALFORMED],
        'empty' => ['', Parser::REJECT_MALFORMED]];
    foreach ($cases as $name => [$payload, $reason]) {
        try {
            Parser::parse($payload);
            fail("$name was parsed");
        } catch (XmlRejected $rejected) {
            same($reason, $rejected->reason, "$name rejection reason");
        }
    }
});

test('parser probes are refused by the documents API in both modes, with no file content', function (): void {
    $hostname = HOSTNAME_CONTENT;
    foreach (['vulnerable', 'secure'] as $mode) {
        $server = seeded($mode);
        foreach (parser_probes() as $name => [$payload]) {
            // Direct call: the lab class sees the exact bytes (UTF-16 cannot travel inside JSON).
            $direct = lab(DocumentApi::class)->run('api.documents_search', ['body' => $payload, 'clearance' => 'restricted'], $mode);
            $reply = api_reply($direct->result);
            check(in_array($reply['status'], [400, 413], true), "$name ($mode): refused, got " . $reply['status']);
            same([], $reply['ids'], "$name ($mode): no documents");
            check($hostname === '' || !str_contains($reply['body'], $hostname), "$name ($mode): no hostname in the reply");
            check(!str_contains($reply['body'], 'root:'), "$name ($mode): no passwd content");
            check(!str_contains($reply['body'], 'hahaha'), "$name ($mode): no entity expansion");
            if ($name === 'oversized body') {
                same([413, 'request-too-large'], [$reply['status'], $reply['code']], "oversized ($mode)");
                [$status] = request($server, 'POST', '/v1/ops/api.documents_search',
                    ['params' => ['body' => $payload, 'clearance' => 'internal']], ['x-nexacorp-service-key' => SERVICE_KEY]);
                same(413, $status, "oversized request refused by the service ($mode)");
                continue;
            }
            if (!mb_check_encoding($payload, 'UTF-8')) {
                continue;
            }
            $routed = op($server, 'api.documents_search', ['body' => $payload, 'clearance' => 'restricted']);
            same(400, api_reply($routed['result'])['status'], "$name ($mode) through the router");
            same([], $routed['meta']['selected'], "$name ($mode): nothing selected");
            check($hostname === '' || !str_contains(Server::encode($routed), $hostname), "$name ($mode): no hostname anywhere");
        }
        [$status, $health] = request($server, 'GET', '/healthz');
        same([200, true], [$status, $health['ok']], "healthy after the probes ($mode)");
    }
});
