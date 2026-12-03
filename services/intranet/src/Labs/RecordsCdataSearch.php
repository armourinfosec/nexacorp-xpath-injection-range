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
 * RecordsRegistry SOAP service, SearchRecords (soap.records_search): keyword search over the document registry for
 * the records-management integration. Restricted documents are outside the integration's scope.
 */
final class RecordsCdataSearch implements Lab
{
    public const ID = 'soap-records-cdata-filter';
    public const DATASET = 'registry.xml';
    public const OPS = ['soap.records_search'];
    public const SEED = [];
    public const NS = 'urn:nexacorp:records:2021';

    private const KEYWORDS = '/^[A-Za-z0-9 ._-]{1,60}$/';
    private const MAX_RESULTS = 25;
    /** The integration's scope: every classification below restricted. */
    private const SCOPE = 'confidential';

    private DOMXPath $xpath;

    public function __construct(DOMDocument $document)
    {
        $this->xpath = new DOMXPath($document);
    }

    public static function applySeed(DOMDocument $document, array $seed): void
    {
    }

    public function run(string $op, array $params, string $mode): Result
    {
        return $mode === 'secure' ? $this->searchSecure($params) : $this->searchVulnerable($params);
    }

    // @region vulnerable
    // Root cause: a legacy filter inspects the raw message for quotes and character references, but only in the
    // text between tags. A CDATA section looks like markup to that test, and the parser hands its content to the
    // handler as plain text, which is then concatenated into the literal.
    /** @param array<string, string> $params */
    private function searchVulnerable(array $params): Result
    {
        if (self::suspicious($params['envelope'] ?? '')) {
            return Soap::fault(Soap::version($params), 'Client', 'The request contains characters that are not allowed.',
                null, 'validation');
        }
        $request = Soap::read($params, self::NS, 'SearchRecords');
        if ($request instanceof Result) {
            return $request;
        }
        $keywords = trim($request->text('keywords') ?? '');
        $expression = "/registry/document[@classification!='restricted' and contains(keywords,'" . $keywords . "')]";
        $nodes = @$this->xpath->query($expression);
        if ($nodes === false) {
            return Soap::fault($request->version, 'Server', 'The search could not be completed.', $expression,
                'query_error');
        }
        return self::respond($request, $nodes, $expression);
    }

    /** The 2019 gateway rule: no quotes or character references in the text between tags. */
    private static function suspicious(string $envelope): bool
    {
        preg_match_all('/>([^<]*)</', $envelope, $texts);
        foreach ($texts[1] as $text) {
            if (preg_match('/[\'"]|&#|&apos;|&quot;/i', $text) === 1) {
                return true;
            }
        }
        return false;
    }
    // @endregion

    // @region secure
    // Defence: the check runs on the parsed value (CDATA, entities and character references are already decoded
    // there), the value enters the expression only as a DOMXPath::quote() literal, and documents outside the
    // integration's scope are removed in code as well.
    /** @param array<string, string> $params */
    private function searchSecure(array $params): Result
    {
        $request = Soap::read($params, self::NS, 'SearchRecords');
        if ($request instanceof Result) {
            return $request;
        }
        $keywords = trim($request->text('keywords') ?? '');
        if (preg_match(self::KEYWORDS, $keywords) !== 1) {
            return Soap::fault($request->version, 'Client',
                'keywords: 1 to 60 letters, digits, spaces, dots, dashes or underscores.', null, 'validation');
        }
        $expression = "/registry/document[@classification!='restricted' and contains(keywords,"
            . XPathQuote::literal($keywords) . ')]';
        $inScope = array_filter(iterator_to_array($this->xpath->query($expression), false),
            static fn (DOMNode $d): bool => $d instanceof DOMElement && Registry::cleared($d, self::SCOPE));
        return self::respond($request, $inScope, $expression);
    }
    // @endregion

    /** @param iterable<DOMNode> $nodes */
    private static function respond(Soap $request, iterable $nodes, string $expression): Result
    {
        $documents = array_slice(Registry::newestFirst($nodes), 0, self::MAX_RESULTS);
        $fill = static function (DOMElement $response) use ($documents): void {
            Soap::add($response, 'count', (string) count($documents));
            $list = Soap::add($response, 'records');
            foreach ($documents as $document) {
                $item = Soap::add($list, 'record', null, ['id' => $document->getAttribute('id'),
                    'classification' => $document->getAttribute('classification')]);
                foreach (['title', 'type', 'owner', 'department', 'updated'] as $field) {
                    Soap::add($item, $field, Registry::text($document, $field));
                }
            }
        };
        $ids = array_map(static fn (DOMElement $d): string => $d->getAttribute('id'), $documents);
        return $request->respond('rec', $fill, $ids, $expression);
    }
}
