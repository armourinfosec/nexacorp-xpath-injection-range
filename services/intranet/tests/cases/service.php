<?php

declare(strict_types=1);

// Router, keys, control API, runtime state, rate limits and where seed values may live.

use NexaCorp\Intranet\Labs\DocumentSearch;
use NexaCorp\Intranet\Labs\ExpertSearch;
use NexaCorp\Intranet\Server;

test('healthz and info report the engine', function (): void {
    $server = server();
    [$status, $health] = request($server, 'GET', '/healthz');
    same(200, $status, 'healthz status');
    same([true, 'intranet', 'libxml2', LIBXML_DOTTED_VERSION, 'PHP DOMXPath', PHP_VERSION, '1.0', false, true],
        [$health['ok'], $health['service'], $health['engine'], $health['engine_version'], $health['binding'],
            $health['binding_version'], $health['xpath_version'], $health['variable_binding'], $health['quote_available']],
        'healthz fields');
    same(405, request($server, 'POST', '/healthz')[0], 'healthz is GET only');
    [$status, $info] = control($server, 'GET', 'info');
    same(200, $status, 'info status');
    same(['intranet', 'libxml2', LIBXML_DOTTED_VERSION, 'PHP DOMXPath', PHP_VERSION, '1.0', false, true],
        [$info['service'], $info['engine'], $info['engine_version'], $info['binding'], $info['binding_version'],
            $info['xpath_version'], $info['variable_binding'], $info['quote_available']], 'info engine');
    same([false, false, false, 'rejected', 65536, 4194304, 'none'],
        [$info['parser']['resolve_entities'], $info['parser']['load_dtd'], $info['parser']['network'],
            $info['parser']['doctype'], $info['parser']['max_body_bytes'], $info['parser']['max_document_bytes'],
            $info['parser']['extension_functions']], 'parser settings');
    check(is_int($info['process']['uid']) && is_bool($info['process']['read_only_root']) && is_bool($info['process']['egress']),
        'process fields');
    echo '        (info: uid ' . $info['process']['uid'] . ', read_only_root '
        . var_export($info['process']['read_only_root'], true) . ', egress '
        . var_export($info['process']['egress'], true) . ')' . PHP_EOL;
});

test('control and service endpoints need their own key', function (): void {
    $server = server();
    $routes = [['GET', '/v1/control/status', null], ['GET', '/v1/control/info', null],
        ['POST', '/v1/control/labs/blind-document-search/reset', ['seed' => ['release_code' => 'X']]],
        ['POST', '/v1/control/labs/blind-document-search/mode', ['mode' => 'secure']],
        ['POST', '/v1/control/baseline/reset', []],
        ['POST', '/v1/control/labs/no-such-lab/reset', []]];
    foreach ($routes as [$method, $path, $body]) {
        foreach ([[], ['x-nexacorp-control-key' => 'wrong'], ['x-nexacorp-service-key' => SERVICE_KEY],
                  ['x-nexacorp-control-key' => '']] as $headers) {
            same([401, ['ok' => false, 'error' => ['kind' => 'unauthorized']]], request($server, $method, $path, $body, $headers),
                "$method $path with " . show($headers));
        }
    }
    $labs = control($server, 'GET', 'status')[1]['labs'];
    same(['vulnerable', false], [$labs['blind-document-search']['mode'], $labs['blind-document-search']['seeded']],
        'refused calls changed nothing');
    foreach (['/v1/ops/departments.lookup', '/v1/data/stats', '/v1/ops/no.such.op'] as $path) {
        foreach ([[], ['x-nexacorp-service-key' => 'wrong'], ['x-nexacorp-control-key' => CONTROL_KEY]] as $headers) {
            same([401, ['ok' => false, 'error' => ['kind' => 'unauthorized']]],
                request($server, 'POST', $path, ['params' => ['code' => 'FIN']], $headers), "$path with " . show($headers));
        }
    }
    $keyless = server(['service_key' => '', 'control_key' => '']);
    same(401, request($keyless, 'GET', '/v1/control/status', null, ['x-nexacorp-control-key' => ''])[0],
        'an empty control key never matches');
    same(401, request($keyless, 'POST', '/v1/data/stats', [], ['x-nexacorp-service-key' => ''])[0],
        'an empty service key never matches');
});

test('unknown routes, ops, labs and queries are 404; bad bodies are refused', function (): void {
    $server = server();
    $service = ['x-nexacorp-service-key' => SERVICE_KEY];
    same(404, request($server, 'POST', '/v1/ops/directory.search', [], $service)[0], 'op of another service');
    same(404, request($server, 'POST', '/v1/data/customers_list', [], $service)[0], 'unknown query');
    same(404, control($server, 'POST', 'labs/basic-employee-directory/reset', ['seed' => []])[0], 'lab of another service');
    same(404, request($server, 'GET', '/index.php')[0], 'unknown path');
    same(405, request($server, 'GET', '/v1/ops/departments.lookup', null, $service)[0], 'ops are POST only');
    same(400, request($server, 'POST', '/v1/ops/departments.lookup', '{not json', $service)[0], 'invalid JSON');
    same(400, request($server, 'POST', '/v1/ops/departments.lookup', '[1,2]', $service)[0], 'JSON list');
    same(413, request($server, 'POST', '/v1/ops/departments.lookup', str_repeat(' ', 65537), $service)[0], 'over 64 KB');
    same(400, control($server, 'POST', 'labs/blind-document-search/mode', ['mode' => 'patched'])[0], 'unknown mode');
    same(400, control($server, 'POST', 'labs/blind-document-search/reset', ['seed' => []])[0], 'missing seed value');
    same(400, control($server, 'POST', 'labs/xpath1-expert-search-axes/reset', ['seed' => ['passphrase' => ['x']]])[0],
        'bad seed value');
    foreach (['vulnerable', 'secure'] as $mode) {
        $server = seeded($mode);
        $long = op($server, 'documents.search', ['q' => str_repeat('a', 513), 'clearance' => 'internal']);
        same([false, 'validation', 'That value is too long.'], [$long['ok'], $long['error']['kind'], $long['error']['message']],
            "parameters over 512 characters ($mode)");
        same($mode, $long['meta']['mode'], 'meta.mode on a refused request');
        same('validation', op($server, 'departments.lookup', ['code' => ['FIN']])['error']['kind'], "array parameter ($mode)");
        same(true, op($server, 'documents.search', ['q' => str_repeat('a', 512), 'clearance' => 'internal'])['ok'],
            "512 characters are fine ($mode)");
    }
});

test('op responses carry the full meta block', function (): void {
    $server = seeded('vulnerable');
    $keys = ['op', 'mode', 'selected', 'count', 'elapsed_ms', 'error_kind', 'expression', 'event'];
    $r = op($server, 'documents.search', ['q' => 'policy', 'clearance' => 'internal']);
    same($keys, array_keys($r['meta']), 'meta keys');
    same(['documents.search', 'vulnerable', count($r['meta']['selected']), null, null],
        [$r['meta']['op'], $r['meta']['mode'], $r['meta']['count'], $r['meta']['error_kind'], $r['meta']['event']], 'meta values');
    check(is_int($r['meta']['elapsed_ms']) && $r['meta']['elapsed_ms'] >= 0, 'elapsed_ms');
    $e = op($server, 'departments.lookup', ['code' => 'NOPE']);
    same($keys, array_keys($e['meta']), 'meta keys on errors');
    same(['not_found', 0], [$e['meta']['error_kind'], $e['meta']['count']], 'error meta');
    same(['kind', 'message'], array_keys($e['error']), 'error shape (no detail)');
});

test('status, mode and reset: defaults, persistence across requests, restart', function (): void {
    $server = server();
    [$status, $state] = control($server, 'GET', 'status');
    same(200, $status, 'status');
    same('intranet', $state['service'], 'service');
    same(array_keys(Server::LABS), array_keys($state['labs']), 'all four labs');
    foreach ($state['labs'] as $lab => $labState) {
        same(['vulnerable', false, null], [$labState['mode'], $labState['seeded'], $labState['last_reset_at']], "$lab defaults");
        check($labState['nodes'] > 1000, "$lab node count");
    }
    mode($server, DocumentSearch::ID, 'secure');
    reset_lab($server, DocumentSearch::ID, ['release_code' => RELEASE_CODE]);
    $after = control($server, 'GET', 'status')[1]['labs'];
    same(['secure', true, gmdate('Y-m-d\TH:i:s\Z', T::$now)],
        [$after[DocumentSearch::ID]['mode'], $after[DocumentSearch::ID]['seeded'], $after[DocumentSearch::ID]['last_reset_at']],
        'reset keeps the mode and marks the lab seeded');
    same('vulnerable', $after[ExpertSearch::ID]['mode'], 'other labs untouched');
    same('secure', op($server, 'documents.search', ['q' => 'x', 'clearance' => 'internal'])['meta']['mode'],
        'ops run in the lab mode');
    same('vulnerable', op($server, 'documents.expert_search', ['filter' => "type='x'", 'clearance' => 'internal'])['meta']['mode'],
        'each lab has its own mode');

    $restarted = server(['state_dir' => dirs($server)['state']]); // fresh tmpfs, same volume: a container restart
    $fresh = control($restarted, 'GET', 'status')[1]['labs'][DocumentSearch::ID];
    same(['vulnerable', false], [$fresh['mode'], $fresh['seeded']], 'after a restart: default mode, not seeded');

    $secureByDefault = server(['default_mode' => 'secure']);
    foreach (control($secureByDefault, 'GET', 'status')[1]['labs'] as $lab => $labState) {
        same('secure', $labState['mode'], "$lab starts in NEXACORP_DEFAULT_MODE");
    }
});

test('rate limit: 10 attempts per 5 minutes per form, cleared on reset, in both modes', function (): void {
    $start = T::$now;
    $forms = [
        ['documents.release', ['id' => 'DOC-2026-0187'], 'code', RELEASE_CODE, DocumentSearch::ID, ['release_code' => RELEASE_CODE]],
        ['archives.unlock', ['id' => 'LH-2026-03'], 'passphrase', PASSPHRASE, ExpertSearch::ID, ['passphrase' => PASSPHRASE]],
    ];
    foreach (['vulnerable', 'secure'] as $mode) {
        $server = seeded($mode);
        foreach ($forms as [$op, $params, $field, $secret, $lab, $seed]) {
            T::$now = $start;
            for ($i = 1; $i <= 10; $i++) {
                same('invalid_code', op($server, $op, $params + [$field => 'wrong' . $i])['error']['kind'], "$op attempt $i ($mode)");
            }
            $limited = op($server, $op, $params + [$field => $secret]);
            same([false, 'rate_limited', 'Too many attempts. Try again in a few minutes.'],
                [$limited['ok'], $limited['error']['kind'], $limited['error']['message']], "$op 11th attempt ($mode)");
            T::$now = $start + 299;
            same('rate_limited', op($server, $op, $params + [$field => $secret])['error']['kind'], "$op still limited at 299 s");
            T::$now = $start + 301;
            same(true, op($server, $op, $params + [$field => $secret])['ok'], "$op allowed again after 5 minutes ($mode)");
            for ($i = 1; $i <= 10; $i++) {
                op($server, $op, $params + [$field => 'wrong']);
            }
            same('rate_limited', op($server, $op, $params + [$field => $secret])['error']['kind'], "$op limited again");
            reset_lab($server, $lab, $seed);
            same(true, op($server, $op, $params + [$field => $secret])['ok'], "$op counter cleared by reset ($mode)");
        }
    }
    T::$now = $start;
    $server = seeded('vulnerable');
    for ($i = 1; $i <= 10; $i++) {
        op($server, 'documents.release', ['id' => 'DOC-2026-0187', 'code' => 'wrong']);
    }
    same(true, op($server, 'archives.unlock', ['id' => 'LH-2026-03', 'passphrase' => PASSPHRASE])['ok'],
        'each form has its own counter');
});

test('seeded values never reach STATE_DIR', function (): void {
    $server = seeded('vulnerable');
    op($server, 'documents.release', ['id' => 'DOC-2026-0187', 'code' => RELEASE_CODE]);
    op($server, 'archives.unlock', ['id' => 'LH-2026-03', 'passphrase' => PASSPHRASE]);
    data($server, 'audit_append', ['action' => 'document.released', 'actor' => 'U1104', 'ip' => '10.20.1.4',
        'detail' => 'DOC-2026-0187']);
    $dirs = dirs($server);
    $stateFiles = files_below($dirs['state']);
    check($stateFiles !== [], 'the audit journal was written to STATE_DIR');
    foreach ($stateFiles as $file) {
        $content = (string) file_get_contents($file);
        check(!str_contains($content, RELEASE_CODE) && !str_contains($content, PASSPHRASE), basename($file) . ' holds no seed value');
    }
    $runtime = implode('', array_map('file_get_contents', files_below($dirs['runtime'])));
    check(str_contains($runtime, RELEASE_CODE) && str_contains($runtime, PASSPHRASE),
        'seed values live in the runtime directory (tmpfs) instead');
    foreach (glob(LABS_DIR . '/*/data/*.xml') ?: [] as $dataset) {
        $content = (string) file_get_contents($dataset);
        check(!str_contains($content, RELEASE_CODE) && !str_contains($content, PASSPHRASE),
            basename(dirname($dataset, 2)) . ' dataset untouched');
    }
});
