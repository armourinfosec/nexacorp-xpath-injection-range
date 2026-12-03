<?php

declare(strict_types=1);

namespace NexaCorp\Intranet\Labs;

use DOMDocument;
use DOMElement;
use DOMNode;
use DOMXPath;
use NexaCorp\Intranet\Registry;
use NexaCorp\Intranet\Result;
use NexaCorp\Intranet\Soap;
use NexaCorp\Intranet\XPathQuote;

/**
 * RecordsRegistry SOAP service, GetDocuments (soap.records_get_documents): the records-management integration
 * fetches documents by id, <rec:ids> being an ArrayOfString, and gets each document's retention schedule and
 * reference back. Restricted documents are outside the integration's scope.
 */
final class RecordsDocumentArray implements Lab
{
    public const ID = 'soap-records-document-array';
    public const DATASET = 'registry.xml';
    public const OPS = ['soap.records_get_documents'];
    public const SEED = ['legal_hold_ref'];
    public const NS = 'urn:nexacorp:records:2021';

    private const HELD_DOCUMENT = 'DOC-2026-0046';
    private const MAX_IDS = 20;
    private const DOCUMENT_ID = '/^DOC-\d{4}-\d{4}$/';
    /** The integration's scope: every classification below restricted. */
    private const SCOPE = 'confidential';

    private DOMXPath $xpath;

    public function __construct(DOMDocument $document)
    {
        $this->xpath = new DOMXPath($document);
    }

    public static function applySeed(DOMDocument $document, array $seed): void
    {
        $target = Registry::byId((new DOMXPath($document))->query('/registry/document'), self::HELD_DOCUMENT);
        ($target === null ? null : Registry::child($target, 'retention'))
            ?->setAttribute('reference', $seed['legal_hold_ref'] ?? '');
    }

    public function run(string $op, array $params, string $mode): Result
    {
        $request = Soap::read($params, self::NS, 'GetDocuments');
        if ($request instanceof Result) {
            return $request;
        }
        $list = $request->child('ids');
        $ids = $list === null ? [] : array_map(static fn (DOMElement $item): string => trim($item->textContent),
            $request->children($list, 'string'));
        if ($ids === [] || count($ids) > self::MAX_IDS) {
            return Soap::fault($request->version, 'Client', 'Send between 1 and ' . self::MAX_IDS . ' document ids.',
                null, 'validation');
        }
        return $mode === 'secure' ? $this->getSecure($request, $ids) : $this->getVulnerable($request, $ids);
    }

    // @region vulnerable
    // Root cause: every id of the array becomes one comparison, and the comparisons are joined with "or" inside
    // parentheses. A quote in any id closes its literal; a ")" then closes the group early, and whatever follows
    // is no longer held back by the restricted filter behind it.
    /** @param list<string> $ids */
    private function getVulnerable(Soap $request, array $ids): Result
    {
        $conditions = array_map(static fn (string $id): string => "@id='" . $id . "'", $ids);
        $expression = '/registry/document[(' . implode(' or ', $conditions) . ") and @classification!='restricted']";
        $nodes = @$this->xpath->query($expression);
        if ($nodes === false) {
            return Soap::fault($request->version, 'Server', 'The documents could not be retrieved.', $expression,
                'query_error');
        }
        return self::respond($request, $nodes, $expression);
    }
    // @endregion

    // @region secure
    // Defence: each id must have the document id format, enters the expression only as a DOMXPath::quote()
    // literal, and documents outside the integration's scope are removed in code as well.
    /** @param list<string> $ids */
    private function getSecure(Soap $request, array $ids): Result
    {
        foreach ($ids as $id) {
            if (preg_match(self::DOCUMENT_ID, $id) !== 1) {
                return Soap::fault($request->version, 'Client', 'Each id must look like DOC-2026-0001.', null,
                    'validation');
            }
        }
        $conditions = array_map(static fn (string $id): string => '@id=' . XPathQuote::literal($id), $ids);
        $expression = '/registry/document[(' . implode(' or ', $conditions) . ") and @classification!='restricted']";
        $inScope = array_filter(iterator_to_array($this->xpath->query($expression), false),
            static fn (DOMNode $d): bool => $d instanceof DOMElement && Registry::cleared($d, self::SCOPE));
        return self::respond($request, $inScope, $expression);
    }
    // @endregion

    /** @param iterable<DOMNode> $nodes */
    private static function respond(Soap $request, iterable $nodes, string $expression): Result
    {
        $documents = array_slice(Registry::newestFirst($nodes), 0, self::MAX_IDS);
        $fill = static function (DOMElement $response) use ($documents): void {
            $list = Soap::add($response, 'documents');
            foreach ($documents as $document) {
                $item = Soap::add($list, 'document', null, ['id' => $document->getAttribute('id'),
                    'classification' => $document->getAttribute('classification')]);
                foreach (['title', 'type', 'owner', 'department', 'status', 'updated'] as $field) {
                    Soap::add($item, $field, Registry::text($document, $field));
                }
                $retention = Registry::child($document, 'retention');
                if ($retention !== null) {
                    $record = Soap::add($item, 'retention');
                    Soap::add($record, 'schedule', $retention->getAttribute('schedule'));
                    Soap::add($record, 'years', $retention->getAttribute('years'));
                    if ($retention->hasAttribute('hold')) {
                        Soap::add($record, 'legalHold', $retention->getAttribute('hold'));
                    }
                    Soap::add($record, 'reference', $retention->getAttribute('reference'));
                }
            }
        };
        $ids = array_map(static fn (DOMElement $d): string => $d->getAttribute('id'), $documents);
        return $request->respond('rec', $fill, $ids, $expression);
    }
}
