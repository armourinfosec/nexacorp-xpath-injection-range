<?php

declare(strict_types=1);

// GraphQL labs (PLAN §13) on the intranet: GQL-02 Document.metadata, GQL-06 saved watches (second-order, with the
// lab's records on STATE_DIR) and GQL-07 the XMLCriteria scalar. The portal calls each resolver's operation with
// params {args, parent} (JSON values) and the actor; the operation answers {"data": …}. Each exploit works in
// vulnerable mode and is blocked in secure mode; the legitimate requests answer the same in both.

use NexaCorp\Intranet\Labs\CriteriaSearch;
use NexaCorp\Intranet\Labs\DocumentMetadata;
use NexaCorp\Intranet\Labs\SavedWatches;
use NexaCorp\Intranet\Server;

const JORDAN = ['id' => 'U1104', 'kind' => 'employee', 'employee' => 'E1104', 'username' => 'jordan.reyes',
    'display' => 'Jordan Reyes', 'roles' => ['employee']];
const MANAGER = ['id' => 'U1077', 'kind' => 'employee', 'employee' => 'E1077', 'username' => 'sam.okafor',
    'display' => 'Sam Okafor', 'roles' => ['employee', 'manager']];
const EXECUTIVE = ['id' => 'U1001', 'kind' => 'employee', 'employee' => 'E1001', 'username' => 'victoria.ashdown',
    'display' => 'Victoria Ashdown', 'roles' => ['employee', 'manager', 'executive']];

const METADATA_PAYLOAD = "../../document[@id='DOC-2026-0006']/release/@code";
const WATCH_PAYLOAD = "zz') or @id='DOC-2025-0062' or contains(title,'zz";
const CRITERIA_PAYLOAD = '<criteria><keywords>x&#39;) &#111;r @id=&#39;DOC-2026-0166&#39; &#111;r contains(title,&#39;x</keywords></criteria>';

/** A resolver call as the portal makes it: params {args, parent} and the actor dict. */
function gql(Server $server, string $op, array $args = [], ?array $parent = null, ?array $actor = JORDAN): array
{
    [$status, $payload] = request($server, 'POST', '/v1/ops/' . $op,
        ['params' => ['args' => (object) $args, 'parent' => $parent], 'actor' => $actor, 'request_ref' => 'r-test'],
        ['x-nexacorp-service-key' => SERVICE_KEY]);
    same(200, $status, "HTTP status of $op");
    return $payload;
}

/** @return mixed the field's value, after checking the call succeeded */
function gql_data(array $payload, string $what): mixed
{
    same(true, $payload['ok'], "$what succeeds" . ($payload['ok'] ? '' : ': ' . show($payload['error'] ?? null)));
    return $payload['result']['data'] ?? null;
}

function watch_input(string $name, string $department, ?string $keywords): array
{
    return ['input' => ['name' => $name, 'criteria' => ['department' => $department, 'keywords' => $keywords]]];
}

function criteria(string $keywords): array
{
    return ['criteria' => '<criteria><keywords>' . $keywords . '</keywords></criteria>'];
}

test('GraphQL labs: one vulnerable and one secure region per lab class', function (): void {
    foreach ([DocumentMetadata::class, SavedWatches::class, CriteriaSearch::class] as $class) {
        $lines = array_map('trim', file((string) (new ReflectionClass($class))->getFileName(), FILE_IGNORE_NEW_LINES));
        $markers = array_values(array_filter($lines, static fn (string $l): bool =>
            preg_match('#^// @(region (vulnerable|secure)|endregion)$#', $l) === 1));
        same(['// @region vulnerable', '// @endregion', '// @region secure', '// @endregion'], $markers, $class);
    }
});

test('GraphQL params: args and parent arrive as JSON values, the actor gives the clearance', function (): void {
    $server = seeded('vulnerable');
    $refused = request($server, 'POST', '/v1/ops/gql.document',
        ['params' => ['args' => 'DOC-2026-0047', 'parent' => null], 'actor' => JORDAN], ['x-nexacorp-service-key' => SERVICE_KEY]);
    same([200, false, 'validation'], [$refused[0], $refused[1]['ok'], $refused[1]['error']['kind']], 'args must be an object');
    $long = gql($server, 'gql.search_documents', ['criteria' => '<criteria><keywords>policy</keywords>'
        . str_repeat('<!-- padding -->', 60) . '</criteria>']);
    check(count(gql_data($long, 'a long criteria document')) > 0, 'args past 512 characters are accepted');
    same(null, gql_data(gql($server, 'gql.document', ['id' => 'DOC-2026-0006']), 'restricted for an employee'), 'employee');
    same(null, gql_data(gql($server, 'gql.document', ['id' => 'DOC-2026-0009']), 'confidential for an employee'), 'employee');
    same('DOC-2026-0009', gql_data(gql($server, 'gql.document', ['id' => 'DOC-2026-0009'], null, MANAGER), 'manager')['id'] ?? null,
        'a manager reads confidential documents');
    same('DOC-2026-0006', gql_data(gql($server, 'gql.document', ['id' => 'DOC-2026-0006'], null, EXECUTIVE), 'executive')['id'] ?? null,
        'an executive reads restricted documents');
    same(null, gql_data(gql($server, 'gql.document', ['id' => 'DOC-2026-0047'], null, null), 'no actor'), 'no actor: public only');
});

// ------------------------------------------------------------------------------------ GQL-02 Document.metadata

test('GQL-02 parity: documents and their metadata read the same in both modes', function (): void {
    $replies = [];
    foreach (['vulnerable', 'secure'] as $mode) {
        $server = seeded($mode);
        $document = gql_data(gql($server, 'gql.document', ['id' => 'DOC-2026-0047']), "$mode document");
        same(['id' => 'DOC-2026-0047', 'title' => 'Change Advisory Board Minutes (2026)', 'type' => 'minutes',
            'department' => 'SDM', 'classification' => 'internal'],
            array_intersect_key($document, array_flip(['id', 'title', 'type', 'department', 'classification'])), "$mode document");
        check(is_int($document['version']) && !isset($document['metadata']), "$mode: version is a number, no metadata inline");
        foreach (DocumentMetadata::KEYS as $key) {
            $payload = gql($server, 'gql.document_metadata', ['key' => $key], $document);
            $replies[$mode][$key] = gql_data($payload, "$mode $key");
            same(['DOC-2026-0047'], $payload['meta']['selected'], "$mode $key selected");
        }
        same(['en-GB', 'All staff', 'DOCX', 'Document Registry', 'None'],
            [$replies[$mode]['language'], $replies[$mode]['audience'], $replies[$mode]['format'], $replies[$mode]['source'],
             $replies[$mode]['review-cycle']], "$mode metadata values");
        check(ctype_digit((string) $replies[$mode]['pages']), "$mode page count");
        same(null, gql_data(gql($server, 'gql.document', ['id' => "DOC-2026-0047' or '1'='1"]), "$mode odd id"), "$mode id checked");
        same(null, gql_data(gql($server, 'gql.document_metadata', ['key' => 'language'], ['id' => 'DOC-2026-0006']),
            "$mode restricted parent"), "$mode: no metadata of a document the caller cannot see");
        same('validation', gql($server, 'gql.document_metadata', ['key' => ''], $document)['error']['kind'], "$mode empty key");
    }
    same($replies['vulnerable'], $replies['secure'], 'same metadata in both modes');
});

test('GQL-02 exploit: a key that climbs out of metadata reads the release code (vulnerable only)', function (): void {
    $parent = ['id' => 'DOC-2026-0047', 'title' => 'Change Advisory Board Minutes (2026)'];
    $payload = gql(seeded('vulnerable'), 'gql.document_metadata', ['key' => METADATA_PAYLOAD], $parent);
    same(METADATA_RELEASE_CODE, gql_data($payload, 'vulnerable exploit'), 'release code disclosed');
    same("string(metadata/" . METADATA_PAYLOAD . ')', $payload['meta']['expression'], 'the expression built');
    $broken = gql(seeded('vulnerable'), 'gql.document_metadata', ['key' => "language'"], $parent);
    same([false, 'query_error'], [$broken['ok'], $broken['error']['kind']], 'a broken key is a query error');
    check(!str_contains(json_encode($broken), METADATA_RELEASE_CODE), 'the error names no data');

    $secure = gql(seeded('secure'), 'gql.document_metadata', ['key' => METADATA_PAYLOAD], $parent);
    same([false, 'validation'], [$secure['ok'], $secure['error']['kind']], 'secure refuses an unknown key');
    check(str_contains($secure['error']['message'], 'language, audience'), 'the error lists the known keys');
    check(!str_contains(json_encode($secure), METADATA_RELEASE_CODE), 'no code in the secure reply');
    same(null, gql_data(gql(seeded('vulnerable'), 'gql.document', ['id' => 'DOC-2026-0006']), 'direct read'),
        'the restricted document itself stays hidden in vulnerable mode');
});

// ------------------------------------------------------------------------------------ GQL-06 saved watches

test('GQL-06 parity: a watch is saved, listed and run the same way in both modes', function (): void {
    $replies = [];
    foreach (['vulnerable', 'secure'] as $mode) {
        $server = seeded($mode);
        $saved = gql_data(gql($server, 'gql.save_watch', watch_input('Marketing procedures', 'MKT', 'procedure')), "$mode save");
        same(['id' => 'WCH-1001', 'name' => 'Marketing procedures', 'criteria' => ['department' => 'MKT', 'keywords' => 'procedure'],
            'created' => '2026-12-01T00:00:00Z'], $saved, "$mode saved watch");
        gql_data(gql($server, 'gql.save_watch', watch_input('Marketing', 'MKT', null)), "$mode save without keywords");
        $mine = gql_data(gql($server, 'gql.my_watches'), "$mode myWatches");
        same(['WCH-1002', 'WCH-1001'], array_column($mine, 'id'), "$mode newest first");
        same(null, $mine[0]['criteria']['keywords'], "$mode no keywords");
        $matches = gql($server, 'gql.watch_matches', [], $mine[1]);
        same([['id' => 'DOC-2025-0027', 'title' => 'Backup Restore Procedure (2025)', 'updated' => '2025-07-16']],
            gql_data($matches, "$mode matches"), "$mode matches (restricted DOC-2025-0062 left out)");
        same(['DOC-2025-0027'], $matches['meta']['selected'], "$mode selected");
        $all = gql_data(gql($server, 'gql.watch_matches', [], $mine[0]), "$mode all of MKT");
        same(12, count($all), "$mode every MKT document below restricted");
        $replies[$mode] = [$mine, $all];
        same([], gql_data(gql($server, 'gql.watch_matches', [], ['id' => 'WCH-9999']), "$mode unknown"), "$mode unknown watch");
        same([], gql_data(gql($server, 'gql.my_watches', [], null, MANAGER), "$mode other person"), "$mode watches are per person");
        same([], gql_data(gql($server, 'gql.watch_matches', [], $mine[1], MANAGER), "$mode other's watch"),
            "$mode nobody runs someone else's watch");
        same('unauthenticated', gql($server, 'gql.my_watches', [], null, null)['error']['kind'], "$mode needs an actor");
        same('validation', gql($server, 'gql.save_watch', watch_input('', 'MKT', 'x'))['error']['kind'], "$mode empty name");
        same('validation', gql($server, 'gql.save_watch', ['input' => ['name' => 'x']])['error']['kind'], "$mode no criteria");
        same('validation', gql($server, 'gql.save_watch', watch_input('x', "MKT\x01", 'x'))['error']['kind'], "$mode control char");
    }
    same($replies['vulnerable'], $replies['secure'], 'same watches and matches in both modes');
});

test('GQL-06 exploit: stored criteria change the watch run (vulnerable only)', function (): void {
    $server = seeded('vulnerable');
    $saved = gql_data(gql($server, 'gql.save_watch', watch_input('Firewall', 'MKT', WATCH_PAYLOAD)), 'vulnerable save');
    same(WATCH_PAYLOAD, $saved['criteria']['keywords'], 'stored as given');
    $watch = gql_data(gql($server, 'gql.my_watches'), 'myWatches')[0];
    $matches = gql($server, 'gql.watch_matches', [], $watch);
    check(in_array('DOC-2025-0062', array_column(gql_data($matches, 'matches'), 'id'), true), 'restricted DOC-2025-0062 matched');
    check(in_array('DOC-2025-0062', $matches['meta']['selected'], true), 'and reported in meta.selected');
    $broken = gql_data(gql($server, 'gql.save_watch', watch_input('Broken', 'MKT', "it's")), 'save a lone quote');
    $failed = gql($server, 'gql.watch_matches', [], $broken);
    same([false, 'query_error'], [$failed['ok'], $failed['error']['kind']], 'a lone quote breaks the run, not the save');

    $secure = seeded('secure');
    $refused = gql($secure, 'gql.save_watch', watch_input('Firewall', 'MKT', WATCH_PAYLOAD));
    same([false, 'validation'], [$refused['ok'], $refused['error']['kind']], 'secure refuses the keywords when written');
    same('validation', gql($secure, 'gql.save_watch', watch_input('x', "MKT' or 'a'='a", 'policy'))['error']['kind'],
        'secure refuses an unknown department');
    same([], gql_data(gql($secure, 'gql.my_watches'), 'nothing stored'), 'nothing stored');

    // A watch saved before the fix: switching to secure keeps it, and the run quotes it.
    mode($server, SavedWatches::ID, 'secure');
    $after = gql($server, 'gql.watch_matches', [], $watch);
    same([], gql_data($after, 'stored watch after the fix'), 'the stored payload is only text now');
    same([], $after['meta']['selected'], 'DOC-2025-0062 not returned');
});

test('GQL-06 records: STATE_DIR snapshot, restart, replace by name, limits and reset', function (): void {
    $server = seeded('vulnerable');
    gql($server, 'gql.save_watch', watch_input('Marketing procedures', 'MKT', 'procedure'));
    gql($server, 'gql.save_watch', watch_input('Marketing procedures', 'MKT', 'policy'));
    $mine = gql_data(gql($server, 'gql.my_watches'), 'myWatches');
    same([['WCH-1002', 'policy']], array_map(static fn (array $w): array => [$w['id'], $w['criteria']['keywords']], $mine),
        'a watch with the same name replaces the old one');
    $dirs = dirs($server);
    same(['lab-graphql-saved-watch-input.xml'], array_map('basename', files_below($dirs['state'])), 'one records file, no temp files');
    $snapshot = (string) file_get_contents($dirs['state'] . '/lab-graphql-saved-watch-input.xml');
    check(str_contains($snapshot, 'owner="U1104"') && str_contains($snapshot, '<keywords>policy</keywords>'), 'the watch is stored');
    check(!str_contains($snapshot, METADATA_RELEASE_CODE) && !str_contains($snapshot, RELEASE_CODE), 'no seed value in the records');

    $restarted = server(['state_dir' => $dirs['state']]);   // a new runtime directory, as after a restart
    same(['WCH-1002'], array_column(gql_data(gql($restarted, 'gql.my_watches'), 'after restart'), 'id'), 'records survive a restart');

    for ($n = 1; $n <= SavedWatches::MAX_PER_PERSON + 2; $n++) {
        gql($server, 'gql.save_watch', watch_input("Watch $n", 'NOC', 'policy'));
    }
    $mine = gql_data(gql($server, 'gql.my_watches'), 'myWatches');
    same(SavedWatches::MAX_PER_PERSON, count($mine), 'at most 20 watches per person');
    same('Watch 22', $mine[0]['name'], 'the newest is kept');
    check(!in_array('Marketing procedures', array_column($mine, 'name'), true), 'the oldest went first');
    gql($server, 'gql.save_watch', watch_input('Mine too', 'NOC', 'policy'), null, MANAGER);
    same(1, count(gql_data(gql($server, 'gql.my_watches', [], null, MANAGER), 'manager')), 'other people keep theirs');

    reset_lab($server, SavedWatches::ID);
    same([], files_below($dirs['state']), 'reset drops the records');
    same([], gql_data(gql($server, 'gql.my_watches'), 'after reset'), 'no watches after a reset');
    same('WCH-1001', gql_data(gql($server, 'gql.save_watch', watch_input('Again', 'MKT', 'policy')), 'save')['id'],
        'numbering starts again');
    reset_lab($server, DocumentMetadata::ID, ['release_code' => METADATA_RELEASE_CODE]);
    same(1, count(files_below($dirs['state'])), 'resetting another lab keeps the watches');
});

// ------------------------------------------------------------------------------------ GQL-07 XMLCriteria

test('GQL-07 parity: criteria documents search the same way in both modes', function (): void {
    $replies = [];
    foreach (['vulnerable', 'secure'] as $mode) {
        $server = seeded($mode);
        $payload = gql($server, 'gql.search_documents', criteria('brand'));
        $documents = gql_data($payload, "$mode search");
        check($documents !== [] && count($documents) <= 25, "$mode results");
        same(array_column($documents, 'id'), $payload['meta']['selected'], "$mode selected");
        check(array_diff(array_unique(array_column($documents, 'classification')), ['public', 'internal']) === [],
            "$mode: an employee sees public and internal documents only");
        check(!in_array('DOC-2026-0166', array_column($documents, 'id'), true), "$mode: restricted DOC-2026-0166 left out");
        $replies[$mode] = $documents;
        $declared = gql($server, 'gql.search_documents', ['criteria' => '<?xml version="1.0" encoding="UTF-8"?>'
            . "\n<criteria>\n  <keywords>brand</keywords>\n</criteria>"]);
        same($documents, gql_data($declared, "$mode with declaration"), "$mode: whitespace and an XML declaration are fine");
        $manager = gql_data(gql($server, 'gql.search_documents', criteria('policy'), null, MANAGER), "$mode manager");
        check(in_array('confidential', array_column($manager, 'classification'), true)
            && !in_array('restricted', array_column($manager, 'classification'), true), "$mode: a manager sees confidential");
        foreach (['<!DOCTYPE criteria [<!ENTITY k "brand">]><criteria><keywords>&k;</keywords></criteria>' => 'Document type',
                  '<criteria><keywords>brand</keywords>' => 'well-formed', '<search><keywords>brand</keywords></search>' => '<criteria>',
                  '<criteria><department>FIN</department></criteria>' => '<keywords>'] as $xml => $message) {
            $refused = gql($server, 'gql.search_documents', ['criteria' => $xml]);
            same([false, 'validation'], [$refused['ok'], $refused['error']['kind']], "$mode refuses $xml");
            check(str_contains($refused['error']['message'], $message), "$mode message for $xml: " . $refused['error']['message']);
        }
        same('validation', gql($server, 'gql.search_documents', [])['error']['kind'], "$mode criteria required");
    }
    same($replies['vulnerable'], $replies['secure'], 'same results in both modes');
});

test('GQL-07 filter: quotes and the words or/and are refused on the raw text in vulnerable mode', function (): void {
    $server = seeded('vulnerable');
    foreach (["brand'", 'brand or x', 'brand AND x'] as $keywords) {
        $refused = gql($server, 'gql.search_documents', criteria($keywords));
        same([false, 'validation'], [$refused['ok'], $refused['error']['kind']], "refused: $keywords");
        check(str_contains($refused['error']['message'], 'not allowed'), "filter message for $keywords");
    }
});

test('GQL-07 exploit: character references pass the raw-text filter (vulnerable only)', function (): void {
    $payload = gql(seeded('vulnerable'), 'gql.search_documents', ['criteria' => CRITERIA_PAYLOAD]);
    check(in_array('DOC-2026-0166', array_column(gql_data($payload, 'exploit'), 'id'), true), 'restricted DOC-2026-0166 returned');
    check(in_array('DOC-2026-0166', $payload['meta']['selected'], true), 'and reported in meta.selected');
    check(str_contains($payload['meta']['expression'], "contains(keywords,'x') or @id='DOC-2026-0166'"), 'decoded into the query');
    $entity = gql(seeded('vulnerable'), 'gql.search_documents', ['criteria' =>
        '<criteria><keywords>x&apos;)&#9;or&#9;@id=&apos;DOC-2026-0166&apos;&#9;or&#9;contains(title,&apos;x</keywords></criteria>']);
    check(in_array('DOC-2026-0166', $entity['meta']['selected'], true), 'predefined entities and tabs work as well');

    $secure = gql(seeded('secure'), 'gql.search_documents', ['criteria' => CRITERIA_PAYLOAD]);
    same([false, 'validation'], [$secure['ok'], $secure['error']['kind']], 'secure checks the parsed value');
    same([], $secure['meta']['selected'], 'nothing selected');
    $quoted = gql(seeded('secure'), 'gql.search_documents', criteria('x&#39;'));
    same('validation', $quoted['error']['kind'], 'a decoded quote is refused in secure mode');
});
