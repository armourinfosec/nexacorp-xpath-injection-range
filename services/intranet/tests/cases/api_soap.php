<?php

declare(strict_types=1);

// SOAP labs (PLAN §13) on the intranet's RecordsRegistry service: SOAP-03 GetDocuments (ArrayOfString) and
// SOAP-06 SearchRecords (CDATA past a raw-message filter). Each exploit works in vulnerable mode and is blocked in
// secure mode; envelope handling (DOCTYPE, version, operation element) is the same in both.

use NexaCorp\Intranet\Labs\RecordsCdataSearch;
use NexaCorp\Intranet\Labs\RecordsDocumentArray;

const SOAP11 = 'http://schemas.xmlsoap.org/soap/envelope/';
const SOAP12 = 'http://www.w3.org/2003/05/soap-envelope';
const RECORDS_NS = 'urn:nexacorp:records:2021';
const GET_DOCUMENTS = 'urn:nexacorp:records:2021#GetDocuments';
const SEARCH_RECORDS = 'urn:nexacorp:records:2021#SearchRecords';

function soap_envelope(string $body, string $version = '1.1'): string
{
    return '<?xml version="1.0" encoding="utf-8"?><soap:Envelope xmlns:soap="' . ($version === '1.1' ? SOAP11 : SOAP12)
        . '"><soap:Body>' . $body . '</soap:Body></soap:Envelope>';
}

/** @param list<string> $ids */
function get_documents_body(array $ids): string
{
    $items = implode('', array_map(static fn (string $id): string => '<rec:string>' . $id . '</rec:string>', $ids));
    return '<rec:GetDocuments xmlns:rec="' . RECORDS_NS . '"><rec:ids>' . $items . '</rec:ids></rec:GetDocuments>';
}

function search_records_body(string $keywords): string
{
    return '<rec:SearchRecords xmlns:rec="' . RECORDS_NS . '"><rec:keywords>' . $keywords . '</rec:keywords></rec:SearchRecords>';
}

function soap_op(\NexaCorp\Intranet\Server $server, string $op, string $action, string $body, string $version = '1.1',
                 ?string $envelope = null): array
{
    return op($server, $op, ['envelope' => $envelope ?? soap_envelope($body, $version), 'soap_version' => $version,
        'action' => $action]);
}

/**
 * The parts of a SOAP reply the tests look at.
 *
 * @return array{status: int, content_type: string, fault: ?string, reason: ?string, ids: list<string>, body: string}
 */
function soap_reply(array $payload): array
{
    $result = $payload['result'];
    $reply = ['status' => $result['status'], 'content_type' => $result['content_type'], 'fault' => null,
        'reason' => null, 'ids' => [], 'body' => $result['body']];
    $document = new DOMDocument();
    check($document->loadXML($result['body'], LIBXML_NONET), 'the reply is well-formed XML');
    $root = $document->documentElement;
    check($root->localName === 'Envelope' && in_array($root->namespaceURI, [SOAP11, SOAP12], true), 'a SOAP envelope');
    foreach ($document->getElementsByTagNameNS($root->namespaceURI, 'Fault') as $fault) {
        if ($root->namespaceURI === SOAP11) {
            $reply['fault'] = trim($fault->getElementsByTagName('faultcode')->item(0)?->textContent ?? '');
            $reply['reason'] = trim($fault->getElementsByTagName('faultstring')->item(0)?->textContent ?? '');
        } else {
            $reply['fault'] = trim($fault->getElementsByTagNameNS(SOAP12, 'Value')->item(0)?->textContent ?? '');
            $reply['reason'] = trim($fault->getElementsByTagNameNS(SOAP12, 'Text')->item(0)?->textContent ?? '');
        }
    }
    foreach (['document', 'record'] as $name) {
        foreach ($document->getElementsByTagNameNS(RECORDS_NS, $name) as $item) {
            $reply['ids'][] = $item->getAttribute('id');
        }
    }
    return $reply;
}

test('SOAP labs: one vulnerable and one secure region per lab class', function (): void {
    foreach ([RecordsDocumentArray::class, RecordsCdataSearch::class] as $class) {
        $lines = array_map('trim', file((string) (new ReflectionClass($class))->getFileName(), FILE_IGNORE_NEW_LINES));
        $markers = array_values(array_filter($lines, static fn (string $l): bool =>
            preg_match('#^// @(region (vulnerable|secure)|endregion)$#', $l) === 1));
        same(['// @region vulnerable', '// @endregion', '// @region secure', '// @endregion'], $markers, $class);
    }
});

// ------------------------------------------------------------------------------------ envelopes (both labs)

test('SOAP envelopes: DOCTYPE, wrong version, wrong operation and SOAP 1.2 faults, in both modes', function (): void {
    $doctype = str_replace('?><soap:Envelope', '?><!DOCTYPE soap:Envelope [<!ENTITY x "y">]><soap:Envelope',
        soap_envelope(search_records_body('&x;')));
    check(str_contains($doctype, '<!DOCTYPE'), 'the probe carries a DOCTYPE');
    foreach (['vulnerable', 'secure'] as $mode) {
        $server = seeded($mode);
        foreach ([['soap.records_search', SEARCH_RECORDS], ['soap.records_get_documents', GET_DOCUMENTS]] as [$op, $action]) {
            $reply = soap_reply(soap_op($server, $op, $action, '', '1.1', $doctype));
            same([500, 'soap:Client', 'The message could not be parsed.'], [$reply['status'], $reply['fault'], $reply['reason']],
                "$mode $op: DOCTYPE refused");
            check(!str_contains($reply['body'], '"y"') && !str_contains($reply['body'], '>y<'), "$mode $op: entity never expanded");
            // a SOAP 1.1 envelope sent as SOAP 1.2
            $reply = soap_reply(soap_op($server, $op, $action, '', '1.2', soap_envelope(get_documents_body(['DOC-2026-0001']))));
            same([500, 'soap:VersionMismatch', 'application/soap+xml; charset=utf-8'],
                [$reply['status'], $reply['fault'], $reply['content_type']], "$mode $op: version mismatch");
            // an operation element that is not the one this action expects
            $reply = soap_reply(soap_op($server, $op, $action, '<rec:Other xmlns:rec="' . RECORDS_NS . '"/>', '1.2'));
            same([400, 'soap:Sender'], [$reply['status'], $reply['fault']], "$mode $op: wrong operation element (1.2 Sender)");
            same([], soap_op($server, $op, $action, '', '1.1', $doctype)['meta']['selected'], "$mode $op: nothing selected");
        }
    }
});

// ------------------------------------------------------------------------------------ SOAP-03 GetDocuments

const DOCUMENT_ARRAY_PAYLOAD = "DOC-2026-0046') or ('a'='b";

test('SOAP-03 parity: documents by id with their retention, restricted ones never returned', function (): void {
    $legit = ['DOC-2026-0001', 'DOC-2026-0013', 'DOC-2026-0009', 'DOC-2026-0046'];
    $replies = [];
    foreach (['vulnerable', 'secure'] as $mode) {
        foreach (['1.1', '1.2'] as $version) {
            $payload = soap_op(seeded($mode), 'soap.records_get_documents', GET_DOCUMENTS, get_documents_body($legit), $version);
            $reply = soap_reply($payload);
            same([200, null], [$reply['status'], $reply['fault']], "$mode $version status");
            same(['text/xml; charset=utf-8', 'application/soap+xml; charset=utf-8'][$version === '1.1' ? 0 : 1],
                $reply['content_type'], "$mode $version content type");
            sort($reply['ids']);
            same(['DOC-2026-0001', 'DOC-2026-0009', 'DOC-2026-0013'], $reply['ids'], "$mode $version ids");
            same($reply['ids'], (function (array $s): array { sort($s); return $s; })($payload['meta']['selected']), 'selected');
            check(str_contains($reply['body'], '<rec:reference>RET-') && !str_contains($reply['body'], LEGAL_HOLD_REF),
                "$mode $version retention references, no legal-hold reference of DOC-2026-0046");
            $replies[$mode][$version] = $reply['body'];
        }
    }
    same($replies['vulnerable'], $replies['secure'], 'same replies in both modes');
    $held = soap_reply(soap_op(seeded('secure'), 'soap.records_get_documents', GET_DOCUMENTS, get_documents_body(['DOC-2026-0048'])));
    check(str_contains($held['body'], '<rec:legalHold>LH-2025-02</rec:legalHold>') && str_contains($held['body'], '<rec:reference>LHR-'),
        'a document under a legal hold shows the matter and its LHR- reference');
    $empty = soap_reply(soap_op(seeded('vulnerable'), 'soap.records_get_documents', GET_DOCUMENTS, get_documents_body([])));
    same([500, 'soap:Client'], [$empty['status'], $empty['fault']], 'an empty array is refused');
});

test('SOAP-03 exploit: an id that closes the group returns the restricted document and its legal-hold reference', function (): void {
    $payload = soap_op(seeded('vulnerable'), 'soap.records_get_documents', GET_DOCUMENTS,
        get_documents_body([DOCUMENT_ARRAY_PAYLOAD]));
    same(['DOC-2026-0046'], $payload['meta']['selected'], 'the restricted document is selected');
    same("/registry/document[(@id='DOC-2026-0046') or ('a'='b') and @classification!='restricted']",
        $payload['meta']['expression'], 'the expression built');
    check(str_contains($payload['result']['body'], '<rec:reference>' . LEGAL_HOLD_REF . '</rec:reference>'),
        'the legal-hold reference is disclosed');

    $secure = soap_op(seeded('secure'), 'soap.records_get_documents', GET_DOCUMENTS, get_documents_body([DOCUMENT_ARRAY_PAYLOAD]));
    $reply = soap_reply($secure);
    same([500, 'soap:Client', 'Each id must look like DOC-2026-0001.'], [$reply['status'], $reply['fault'], $reply['reason']],
        'secure: the id format is enforced');
    same([[], 'validation'], [$secure['meta']['selected'], $secure['meta']['error_kind']], 'secure: nothing selected');
    check(!str_contains($reply['body'], LEGAL_HOLD_REF), 'secure: no reference');
    $quoted = lab(RecordsDocumentArray::class, ['legal_hold_ref' => LEGAL_HOLD_REF])->run('soap.records_get_documents',
        ['envelope' => soap_envelope(get_documents_body(['DOC-2026-0046'])), 'soap_version' => '1.1', 'action' => GET_DOCUMENTS],
        'secure');
    same([], $quoted->selected, 'secure: the restricted document by its own id is outside the scope');
});

test('SOAP-03 vulnerable: a lone quote is a Server fault that names no data', function (): void {
    $payload = soap_op(seeded('vulnerable'), 'soap.records_get_documents', GET_DOCUMENTS, get_documents_body(["DOC-2026-0001'"]));
    $reply = soap_reply($payload);
    same([500, 'soap:Server', 'The documents could not be retrieved.', 'query_error'],
        [$reply['status'], $reply['fault'], $reply['reason'], $payload['meta']['error_kind']], 'query error fault');
});

// ------------------------------------------------------------------------------------ SOAP-06 SearchRecords

const CDATA_PAYLOAD = "<![CDATA[zz') or @id='DOC-2025-0107' or contains(title,'zz]]>";

test('SOAP-06 parity: keyword search answers the same in both modes', function (): void {
    $bodies = [];
    foreach (['vulnerable', 'secure'] as $mode) {
        $payload = soap_op(seeded($mode), 'soap.records_search', SEARCH_RECORDS, search_records_body('retention'));
        $reply = soap_reply($payload);
        same([200, null], [$reply['status'], $reply['fault']], "$mode status");
        check($reply['ids'] !== [] && !in_array('DOC-2025-0107', $reply['ids'], true), "$mode results without restricted documents");
        $bodies[$mode] = $reply['body'];
        $cdata = soap_reply(soap_op(seeded($mode), 'soap.records_search', SEARCH_RECORDS, search_records_body('<![CDATA[retention]]>')));
        same($reply['ids'], $cdata['ids'], "$mode: a CDATA section is read as plain text");
    }
    same($bodies['vulnerable'], $bodies['secure'], 'same reply in both modes');
});

test('SOAP-06 filter: quotes and character references between tags are refused in vulnerable mode', function (): void {
    $server = seeded('vulnerable');
    foreach (["x' or 'a'='a", 'x&apos;) or (&apos;a&apos;=&apos;a', 'x&#39;) or (&#39;a&#39;=&#39;a', 'say "hi"'] as $keywords) {
        $payload = soap_op($server, 'soap.records_search', SEARCH_RECORDS, search_records_body($keywords));
        $reply = soap_reply($payload);
        same([500, 'soap:Client', 'The request contains characters that are not allowed.'],
            [$reply['status'], $reply['fault'], $reply['reason']], "refused: $keywords");
        same(null, $payload['meta']['expression'], "no query for: $keywords");
    }
});

test('SOAP-06 exploit: a CDATA section carries the quote past the filter (vulnerable only)', function (): void {
    $payload = soap_op(seeded('vulnerable'), 'soap.records_search', SEARCH_RECORDS, search_records_body(CDATA_PAYLOAD));
    check(in_array('DOC-2025-0107', $payload['meta']['selected'], true), 'the restricted document is returned');
    same("/registry/document[@classification!='restricted' and contains(keywords,'zz') or @id='DOC-2025-0107' or contains(title,'zz')]",
        $payload['meta']['expression'], 'the expression built');

    foreach (['1.1', '1.2'] as $version) {
        $secure = soap_op(seeded('secure'), 'soap.records_search', SEARCH_RECORDS, search_records_body(CDATA_PAYLOAD), $version);
        $reply = soap_reply($secure);
        same([$version === '1.1' ? 500 : 400, $version === '1.1' ? 'soap:Client' : 'soap:Sender'],
            [$reply['status'], $reply['fault']], "secure $version: the parsed value is validated");
        same([], $secure['meta']['selected'], "secure $version: nothing selected");
    }
});
