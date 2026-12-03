<?php

declare(strict_types=1);

// Assertion helpers and fixtures for tests/run.php.

use NexaCorp\Intranet\Labs\ArchiveBoxes;
use NexaCorp\Intranet\Labs\CriteriaSearch;
use NexaCorp\Intranet\Labs\DepartmentFields;
use NexaCorp\Intranet\Labs\DepartmentLookup;
use NexaCorp\Intranet\Labs\DocumentApi;
use NexaCorp\Intranet\Labs\DocumentFeed;
use NexaCorp\Intranet\Labs\DocumentMetadata;
use NexaCorp\Intranet\Labs\DocumentSearch;
use NexaCorp\Intranet\Labs\ExpertSearch;
use NexaCorp\Intranet\Labs\Lab;
use NexaCorp\Intranet\Labs\LegalReview;
use NexaCorp\Intranet\Labs\RecordsCdataSearch;
use NexaCorp\Intranet\Labs\RecordsDocumentArray;
use NexaCorp\Intranet\Labs\RecordAlerts;
use NexaCorp\Intranet\Labs\RecordsImportPreview;
use NexaCorp\Intranet\Labs\RetentionCheck;
use NexaCorp\Intranet\Labs\RetentionRules;
use NexaCorp\Intranet\Labs\RevisionHistory;
use NexaCorp\Intranet\Labs\SavedWatches;
use NexaCorp\Intranet\Labs\SealedBoxes;
use NexaCorp\Intranet\Labs\SearchContentTypes;
use NexaCorp\Intranet\Parser;
use NexaCorp\Intranet\Server;

// ------------------------------------------------------------------------------------------ runner

final class T
{
    public static int $tests = 0;
    public static int $assertions = 0;
    /** @var list<string> */
    public static array $failures = [];
    public static int $failedTests = 0;
    public static string $current = '';
    public static int $now = 1796083200; // 2026-12-01T00:00:00Z, the clock every test server uses
}

function test(string $name, callable $body): void
{
    T::$tests++;
    T::$current = $name;
    $before = count(T::$failures);
    try {
        $body();
    } catch (Throwable $e) {
        fail(sprintf('uncaught %s: %s at %s:%d', $e::class, $e->getMessage(), $e->getFile(), $e->getLine()));
    }
    if (count(T::$failures) !== $before) {
        T::$failedTests++;
    }
    echo (count(T::$failures) === $before ? '  ok    ' : '  FAIL  ') . $name . PHP_EOL;
}

function fail(string $message): void
{
    T::$failures[] = T::$current . ': ' . $message;
}

function check(bool $condition, string $message): void
{
    T::$assertions++;
    if (!$condition) {
        fail($message);
    }
}

function same(mixed $expected, mixed $actual, string $message): void
{
    T::$assertions++;
    if ($expected !== $actual) {
        fail($message . ': expected ' . show($expected) . ', got ' . show($actual));
    }
}

function show(mixed $value): string
{
    $text = (string) json_encode($value, JSON_UNESCAPED_SLASHES | JSON_UNESCAPED_UNICODE | JSON_INVALID_UTF8_SUBSTITUTE);
    return strlen($text) > 300 ? substr($text, 0, 300) . '...' : $text;
}

// ------------------------------------------------------------------------------------------ fixtures

const SERVICE_KEY = 'test-service-key';
const CONTROL_KEY = 'test-control-key';
const RELEASE_CODE = 'K7MP2QXZ';   // alphabet ABCDEFGHJKLMNPQRSTUVWXYZ23456789
const PASSPHRASE = 'k3mnp7qa';     // alphabet abcdefghijkmnpqrstuvwxyz23456789
const APPROVAL_CODE = 'AP-Q4M7K2XT9R';  // API labs (PLAN §13)
const FEED_RELEASE_CODE = 'R7KQ2MXP';
const LEGAL_HOLD_REF = 'LHR-T4QK7MZ2XA';  // SOAP labs (PLAN §13)
const METADATA_RELEASE_CODE = 'M4QX7KPZ';  // GraphQL labs (PLAN §13)
const SEAL_CODE = 'SC-T7QK2MXP4R';  // Very Hard and Insane labs (PLAN §14)
const DEPOSIT_PASSPHRASE = 'm7kq2xpa';   // SOAP Very Hard and Insane labs (PLAN §14)
const BOX_SEAL_CODE = 'SC-K4QM7XT2PZ';
const HOLD_OVERRIDE_CODE = 'Q7MK2XPT';
const HOLD_RELEASE_REFERENCE = 'RR-T2XQ7KM4PA';
const DISPOSAL_CODE = 'DSP-K7QM2XT4PA';    // GraphQL Very Hard and Insane labs (PLAN §14)
const REVIEWER_BADGE = '482915';
const MATTER_ACCESS_CODE = 'LMA-T4KQ7MXP2Z';
const DELEGATION_CODE = 'DLG-30718264';
const REDACTION_KEY = 'RDK-Q7MK2XPT4A';
const CODE_ALPHABET = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789';
const PASS_ALPHABET = 'abcdefghijkmnpqrstuvwxyz23456789';

define('LABS_DIR', getenv('LABS_DIR') ?: '/opt/nexacorp/labs');
define('DATA_DIR', getenv('DATA_DIR') ?: '/opt/nexacorp/data');
define('TMP', sys_get_temp_dir() . '/intranet-tests-' . bin2hex(random_bytes(4)));
define('HOSTNAME_CONTENT', trim((string) @file_get_contents('/etc/hostname')));

final class Dirs
{
    /** @var array<int, array{runtime: string, state: string}> server object id => its directories */
    public static array $byServer = [];
    public static int $count = 0;
    /** @var list<Server> keeps servers alive so object ids stay unique */
    public static array $servers = [];
}

/** A server with its own runtime and state directories under TMP (a fresh "container"). */
function server(array $overrides = []): Server
{
    $n = ++Dirs::$count;
    $config = $overrides + [
        'service_key' => SERVICE_KEY,
        'control_key' => CONTROL_KEY,
        'default_mode' => 'vulnerable',
        'data_dir' => DATA_DIR,
        'labs_dir' => LABS_DIR,
        'state_dir' => TMP . "/s$n/state",
        'runtime_dir' => TMP . "/s$n/run",
        'clock' => static fn (): int => T::$now,
    ];
    if (!is_dir($config['state_dir'])) {
        mkdir($config['state_dir'], 0700, true);
    }
    $server = new Server($config);
    Dirs::$servers[] = $server;
    Dirs::$byServer[spl_object_id($server)] = ['runtime' => $config['runtime_dir'], 'state' => $config['state_dir']];
    return $server;
}

/** @return array{runtime: string, state: string} */
function dirs(Server $server): array
{
    return Dirs::$byServer[spl_object_id($server)];
}

/** In-process HTTP request: the payload goes through JSON both ways, like the real transport. */
function request(Server $server, string $method, string $path, mixed $body = null, array $headers = []): array
{
    $raw = $body === null ? '' : (is_string($body) ? $body : json_encode($body, JSON_THROW_ON_ERROR));
    [$status, $payload] = $server->handle($method, $path, $headers, $raw);
    return [$status, json_decode(Server::encode($payload), true, 64, JSON_THROW_ON_ERROR)];
}

function op(Server $server, string $op, array $params): array
{
    [$status, $payload] = request($server, 'POST', '/v1/ops/' . $op,
        ['params' => $params, 'actor' => null, 'request_ref' => 'r-test'], ['x-nexacorp-service-key' => SERVICE_KEY]);
    same(200, $status, "HTTP status of $op");
    return $payload;
}

function data(Server $server, string $query, array $params = []): array
{
    [$status, $payload] = request($server, 'POST', '/v1/data/' . $query, ['params' => $params],
        ['x-nexacorp-service-key' => SERVICE_KEY]);
    same(200, $status, "HTTP status of data $query");
    return $payload;
}

function control(Server $server, string $method, string $route, mixed $body = null): array
{
    return request($server, $method, '/v1/control/' . $route, $body, ['x-nexacorp-control-key' => CONTROL_KEY]);
}

function mode(Server $server, string $lab, string $mode): void
{
    [$status, $payload] = control($server, 'POST', "labs/$lab/mode", ['mode' => $mode]);
    same([200, ['ok' => true, 'mode' => $mode]], [$status, $payload], "set $lab to $mode");
}

function reset_lab(Server $server, string $lab, array $seed = []): void
{
    [$status, $payload] = control($server, 'POST', "labs/$lab/reset", ['seed' => $seed]);
    same([200, ['ok' => true]], [$status, $payload], "reset $lab");
}

/** A server with every lab seeded, in the given mode. */
function seeded(string $mode): Server
{
    $server = server();
    reset_lab($server, DepartmentLookup::ID);
    reset_lab($server, DocumentSearch::ID, ['release_code' => RELEASE_CODE]);
    reset_lab($server, ExpertSearch::ID, ['passphrase' => PASSPHRASE]);
    reset_lab($server, DocumentApi::ID);
    reset_lab($server, DepartmentFields::ID, ['approval_code' => APPROVAL_CODE]);
    reset_lab($server, DocumentFeed::ID, ['release_code' => FEED_RELEASE_CODE]);
    reset_lab($server, SearchContentTypes::ID);
    reset_lab($server, RecordsDocumentArray::ID, ['legal_hold_ref' => LEGAL_HOLD_REF]);
    reset_lab($server, RecordsCdataSearch::ID);
    reset_lab($server, DocumentMetadata::ID, ['release_code' => METADATA_RELEASE_CODE]);
    reset_lab($server, SavedWatches::ID);
    reset_lab($server, CriteriaSearch::ID);
    reset_lab($server, RecordsImportPreview::ID);
    reset_lab($server, ArchiveBoxes::ID, ['seal_code' => SEAL_CODE]);
    reset_lab($server, RetentionCheck::ID, ['passphrase' => DEPOSIT_PASSPHRASE]);
    reset_lab($server, SealedBoxes::ID, ['seal_code' => BOX_SEAL_CODE]);
    reset_lab($server, RecordAlerts::ID, ['override_code' => HOLD_OVERRIDE_CODE,
        'release_reference' => HOLD_RELEASE_REFERENCE]);
    reset_lab($server, RetentionRules::ID, ['disposal_code' => DISPOSAL_CODE]);
    reset_lab($server, LegalReview::ID, ['reviewer_badge' => REVIEWER_BADGE, 'access_code' => MATTER_ACCESS_CODE]);
    reset_lab($server, RevisionHistory::ID, ['delegation_code' => DELEGATION_CODE, 'redaction_key' => REDACTION_KEY]);
    foreach (array_keys(Server::LABS) as $lab) {
        mode($server, $lab, $mode);
    }
    return $server;
}

/** A lab object on its own dataset, bypassing the router. @param class-string<Lab> $class */
function lab(string $class, array $seed = []): Lab
{
    $document = Parser::parseFile(LABS_DIR . '/' . $class::ID . '/data/' . $class::DATASET);
    $class::applySeed($document, $seed);
    return new $class($document);
}

function ids(array $payload, string $list = 'documents'): array
{
    return array_column($payload['result'][$list] ?? [], 'id');
}

/** The op payload without timing, mode and expression, for comparing a vulnerable run with a secure one. */
function comparable(array $payload): array
{
    unset($payload['meta']['elapsed_ms'], $payload['meta']['mode'], $payload['meta']['expression']);
    return $payload;
}

function remove_tree(string $path): void
{
    if (is_dir($path) && !is_link($path)) {
        foreach (scandir($path) ?: [] as $entry) {
            if ($entry !== '.' && $entry !== '..') {
                remove_tree($path . '/' . $entry);
            }
        }
        @rmdir($path);
    } elseif (file_exists($path) || is_link($path)) {
        @unlink($path);
    }
}

/** @return list<string> every regular file below $path, sorted */
function files_below(string $path): array
{
    $files = [];
    if (!is_dir($path)) {
        return $files;
    }
    $iterator = new RecursiveIteratorIterator(new RecursiveDirectoryIterator($path, FilesystemIterator::SKIP_DOTS));
    foreach ($iterator as $file) {
        if ($file->isFile()) {
            $files[] = $file->getPathname();
        }
    }
    sort($files);
    return $files;
}

function api_body(string $keywords, string $classification = 'internal'): string
{
    return '<documentSearch><keywords>' . $keywords . '</keywords><classification>' . $classification
        . '</classification></documentSearch>';
}

/**
 * The parts of an API reply the tests look at.
 *
 * @return array{status: int, ids: list<string>, classifications: list<string>, code: ?string, body: string}
 */
function api_reply(array $result): array
{
    $reply = ['status' => $result['status'], 'ids' => [], 'classifications' => [], 'code' => null, 'body' => $result['body']];
    $document = new DOMDocument();
    if ($result['body'] !== '' && $document->loadXML($result['body'], LIBXML_NONET)) {
        $root = $document->documentElement;
        if ($root->nodeName === 'error') {
            $reply['code'] = $root->getAttribute('code');
        }
        foreach ($root->getElementsByTagName('document') as $item) {
            $reply['ids'][] = $item->getAttribute('id');
            $reply['classifications'][] = $item->getAttribute('classification');
        }
    }
    return $reply;
}
