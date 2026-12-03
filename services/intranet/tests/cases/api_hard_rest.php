<?php

declare(strict_types=1);

// Very Hard and Insane REST labs (PLAN §14) on the intranet: REST-VH-03 records import preview (XML API injection)
// and REST-INS-03 records centre archive (basic injection, then an axis in a path segment). Each exploit works in
// vulnerable mode, every injection step is blocked in secure mode, and the normal use reads the same in both.

use NexaCorp\Intranet\Labs\ArchiveBoxes;
use NexaCorp\Intranet\Labs\RecordsImportPreview;

const VENDOR = RecordsImportPreview::VENDOR_TYPE;
const IMPORT_RESTRICTED = 'DOC-2026-0242';
/** The label as sent: x')or@id=('DOC-2026-0242 once the parser has decoded the character references. */
const IMPORT_LABEL = 'x&#39;)&#111;r@id=(&#39;DOC-2026-0242';

function import_preview(\NexaCorp\Intranet\Server $server, string $type, string $body): array
{
    return op($server, 'rest.records_import_preview',
        ['content_type' => $type, 'body' => $body, 'clearance' => 'confidential']);
}

function vendor_file(array $records): string
{
    $xml = '<records>';
    foreach ($records as [$label, $department]) {
        $xml .= "\n  <record><label>$label</label><department>$department</department></record>";
    }
    return $xml . "\n</records>";
}

function legit_batch(): array
{
    return [['Architecture Review Board', 'OPS'], ['Gifts', 'FIN'], ['Treasury forecast 2027', 'FIN']];
}

test('REST-VH-03 parity: JSON and vendor batches preview the same in both modes', function (): void {
    $replies = [];
    foreach (['vulnerable', 'secure'] as $mode) {
        $server = seeded($mode);
        $json = json_encode(['records' => array_map(static fn (array $r): array => ['label' => $r[0],
            'department' => $r[1]], legit_batch())]);
        $a = import_preview($server, 'application/json; charset=utf-8', $json);
        $b = import_preview($server, VENDOR, vendor_file(legit_batch()));
        same(200, $a['result']['status'], "$mode JSON status");
        same(rest_body($a), rest_body($b), "$mode the two formats agree");
        $body = rest_body($a);
        same(['records' => 3, 'duplicates' => 2, 'new' => 1], $body['batch'], "$mode batch totals");
        same(['DOC-2026-0189', 'DOC-2026-0168', 'DOC-2024-0016'], array_column($body['records'][0]['matches'], 'id'),
            "$mode OPS matches, newest first");
        $padded = import_preview($server, VENDOR, vendor_file([["  Architecture\n   Review Board ", 'OPS']]));
        same('Architecture Review Board', rest_body($padded)['records'][0]['label'], "$mode vendor label normalised");
        $replies[$mode] = [comparable($a), comparable($b)];
    }
    same($replies['vulnerable'], $replies['secure'], 'same replies in both modes');
});

test('REST-VH-03 checks every layer the same way in both modes', function (): void {
    foreach (['vulnerable', 'secure'] as $mode) {
        $server = seeded($mode);
        $code = static fn (array $r): array => [$r['result']['status'], rest_body($r)['error']['code'] ?? null];
        same([415, 'unsupported_media_type'], $code(import_preview($server, 'text/plain', 'x')), "$mode type");
        same([400, 'rejected_content'],
            $code(import_preview($server, VENDOR, vendor_file([["x') or ('1", 'FIN']]))), "$mode raw quote");
        same([400, 'rejected_content'],
            $code(import_preview($server, VENDOR, vendor_file([['x&apos;', 'FIN']]))), "$mode named quote");
        same([400, 'rejected_content'],
            $code(import_preview($server, VENDOR, vendor_file([['Profit &#38; loss or not', 'FIN']]))), "$mode words");
        same([400, 'rejected_content'], $code(import_preview($server, VENDOR,
            '<!DOCTYPE records [<!ENTITY q "&#39;">]><records/>')), "$mode markup declaration");
        same([400, 'invalid_label'], $code(import_preview($server, 'application/json',
            json_encode(['records' => [['label' => "x') or ('1", 'department' => 'FIN']]]))), "$mode JSON label");
        same([400, 'invalid_label'], $code(import_preview($server, VENDOR,
            vendor_file([[str_repeat('A', 31), 'FIN']]))), "$mode label length");
        same([400, 'invalid_department'], $code(import_preview($server, VENDOR,
            vendor_file([['Gifts', 'BOARD']]))), "$mode department list");
        same([400, 'too_many_records'], $code(import_preview($server, VENDOR,
            vendor_file(array_fill(0, 21, ['Gifts', 'FIN'])))), "$mode batch size");
    }
});

test('REST-VH-03 exploit: character references pass the screen and lift the restricted record (vulnerable)', function (): void {
    $r = import_preview(seeded('vulnerable'), VENDOR, vendor_file([[IMPORT_LABEL, 'EXEC']]));
    same(200, $r['result']['status'], 'accepted');
    check(in_array(IMPORT_RESTRICTED, $r['meta']['selected'], true), 'restricted record selected');
    check(str_contains($r['result']['body'], 'Project Halcyon'), 'its title is in the reply');
    same("x')or@id=('DOC-2026-0242", rest_body($r)['records'][0]['label'], 'decoded label');

    $s = import_preview(seeded('secure'), VENDOR, vendor_file([[IMPORT_LABEL, 'EXEC']]));
    same([400, 'invalid_label'], [$s['result']['status'], rest_body($s)['error']['code']], 'secure validates the parsed label');
    check(!in_array(IMPORT_RESTRICTED, $s['meta']['selected'], true), 'secure selects nothing');
});

test('REST-VH-03 the restricted record is never listed by a normal preview', function (): void {
    foreach (['vulnerable', 'secure'] as $mode) {
        $r = import_preview(seeded($mode), VENDOR, vendor_file([['Data room scan exceptions', 'EXEC']]));
        same([], rest_body($r)['records'][0]['matches'], "$mode no match for its own title");
    }
});

// ------------------------------------------------------------------------------------------ REST-INS-03

function archive(\NexaCorp\Intranet\Server $server, string $op, array $params = []): array
{
    $r = op($server, $op, $params);
    return [$r['result']['status'], rest_body($r), $r];
}

test('REST-INS-03 parity: series, index and sections read the same in both modes', function (): void {
    $replies = [];
    foreach (['vulnerable', 'secure'] as $mode) {
        $server = seeded($mode);
        [$status, $series] = archive($server, 'rest.archives_series');
        same([200, ['CS', 'FIN', 'OPS', 'PUB']], [$status, array_column($series['series'], 'code')], "$mode series");
        same('/api/v2/archives/index{?series}', $series['_links']['index']['href'], "$mode index link");
        [$status, $index] = archive($server, 'rest.archives_index', ['series' => 'FIN']);
        same([200, ['BOX-0412', 'BOX-0415']], [$status, array_column($index['boxes'], 'id')], "$mode FIN boxes");
        same('/api/v2/archives/boxes/BOX-0412/contents?desk=LDN-CW-FIN', $index['boxes'][0]['_links']['contents']['href'],
            "$mode contents link");
        [$status, $contents] = archive($server, 'rest.archive_box_section',
            ['box' => 'BOX-0412', 'section' => 'contents', 'desk' => 'LDN-CW-FIN']);
        same([200, ['DOC-2024-0020', 'DOC-2024-0023', 'DOC-2024-0036']],
            [$status, array_column($contents['entries'], 'doc')], "$mode contents");
        [$status, $label] = archive($server, 'rest.archive_box_section',
            ['box' => ArchiveBoxes::SEEDED_BOX, 'section' => 'label', 'desk' => 'TOR-LEGAL']);
        same([200, 'Orion Freight dispute: board correspondence'], [$status, $label['entries'][0]['text'] ?? null],
            "$mode sealed box label");
        same(403, archive($server, 'rest.archive_box_section',
            ['box' => ArchiveBoxes::SEEDED_BOX, 'section' => 'contents', 'desk' => 'TOR-LEGAL'])[0], "$mode sealed contents");
        same(404, archive($server, 'rest.archive_box_section',
            ['box' => ArchiveBoxes::SEEDED_BOX, 'section' => 'label', 'desk' => 'LDN-CW-LEGAL'])[0], "$mode wrong desk");
        same(400, archive($server, 'rest.archive_box_section',
            ['box' => 'BOX-0412', 'section' => 'label', 'desk' => "LDN-CW-FIN' or '1'='1"])[0], "$mode desk format");
        same([], archive($server, 'rest.archives_index', ['series' => 'LIT'])[1]['boxes'], "$mode sealed series unlisted");
        $replies[$mode] = [$series, $index, $contents, $label];
    }
    same($replies['vulnerable'], $replies['secure'], 'same replies in both modes');
});

test('REST-INS-03 chain: sealed boxes from the index, then the seal register through an axis (vulnerable)', function (): void {
    $server = seeded('vulnerable');
    [$status, $index] = archive($server, 'rest.archives_index', ['series' => "' or @status='sealed"]);
    same(200, $status, 'index accepts the quote');
    $sealed = array_column($index['boxes'], null, 'id');
    same(['BOX-7702', 'BOX-7718', 'BOX-7731'], array_keys($sealed), 'the sealed boxes');
    same(['E1015', null], [$sealed['BOX-7731']['custodian'], $sealed['BOX-7731']['desk']], 'custodian, desk withheld');
    same('/api/v2/archives/boxes/BOX-7731/label{?desk}', $sealed['BOX-7731']['_links']['label']['href'], 'label link');

    [$status, $register, $raw] = archive($server, 'rest.archive_box_section',
        ['box' => 'BOX-7731', 'section' => 'following-sibling::seal-register', 'desk' => 'TOR-LEGAL']);
    same(200, $status, 'an axis passes the path guard');
    $seals = array_column($register['entries'], 'text', 'box');
    same(SEAL_CODE, $seals['BOX-7731'] ?? null, 'the seal code');
    same(['BOX-7731'], $raw['meta']['selected'], 'selected is the box');
    [$status, $desk] = archive($server, 'rest.archive_box_section',
        ['box' => 'BOX-7731', 'section' => 'parent::desk', 'desk' => 'TOR-LEGAL']);
    check($status === 200 && str_contains(json_encode($desk), SEAL_CODE), 'parent::desk reads it too');
});

test('REST-INS-03 guards: path characters are refused in the vulnerable build too', function (): void {
    $server = seeded('vulnerable');
    foreach (["x' or ../seal-register/seal='a", "x' or following-sibling::seal-register='a", "x' or ..='a"] as $series) {
        same(400, archive($server, 'rest.archives_index', ['series' => $series])[0], "index: $series");
    }
    foreach (['../seal-register', 'contents/item', '..', 'label\\x', "label[@x='a']"] as $section) {
        same(400, archive($server, 'rest.archive_box_section',
            ['box' => 'BOX-7731', 'section' => $section, 'desk' => 'TOR-LEGAL'])[0], "section: $section");
    }
});

test('REST-INS-03 secure: every injection step is refused and the seal code never leaves', function (): void {
    $server = seeded('secure');
    same(400, archive($server, 'rest.archives_index', ['series' => "' or @status='sealed"])[0], 'index');
    foreach (['following-sibling::seal-register', 'parent::desk', 'child::contents', 'label[1]'] as $section) {
        [$status, $body] = archive($server, 'rest.archive_box_section',
            ['box' => 'BOX-7731', 'section' => $section, 'desk' => 'TOR-LEGAL']);
        same(400, $status, "section: $section");
        check(!str_contains(json_encode($body), SEAL_CODE), "no seal code: $section");
    }
});

test('REST-INS-03 seed: the seal code exists only after a reset, outside the dataset', function (): void {
    $dataset = (string) file_get_contents(LABS_DIR . '/' . ArchiveBoxes::ID . '/data/' . ArchiveBoxes::DATASET);
    check(preg_match('#<seal box="BOX-7731" sealed-on="2026-11-14"\s*(/>|></seal>)#', $dataset) === 1,
        'empty seal in the dataset');
    check(!str_contains($dataset, SEAL_CODE), 'no seed value in the dataset');
    $document = lab(ArchiveBoxes::class, ['seal_code' => SEAL_CODE]);
    $r = $document->run('rest.archive_box_section',
        ['box' => 'BOX-7731', 'section' => 'following-sibling::seal-register', 'desk' => 'TOR-LEGAL'], 'vulnerable');
    check(str_contains($r->result['body'], SEAL_CODE), 'seeded through DOM');
});
