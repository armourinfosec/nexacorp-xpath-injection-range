<?php

declare(strict_types=1);

namespace NexaCorp\Intranet\Labs;

use DOMDocument;
use DOMElement;
use DOMNode;
use DOMXPath;
use NexaCorp\Intranet\Parser;
use NexaCorp\Intranet\Registry;
use NexaCorp\Intranet\Result;
use NexaCorp\Intranet\XmlRejected;
use NexaCorp\Intranet\XPathQuote;

/**
 * REST v2 document search (rest.documents_search): POST /api/v2/documents/search with a JSON body
 * {"keywords": "...", "type": "policy"}. For older clients the same endpoint also reads a form body and an XML
 * body <search><keywords>…</keywords><type>…</type></search>.
 */
final class SearchContentTypes implements Lab
{
    public const ID = 'rest-search-content-types';
    public const DATASET = 'registry.xml';
    public const OPS = ['rest.documents_search'];
    public const SEED = [];

    private const KEYWORDS = '/^[A-Za-z0-9 ._-]{1,60}$/';
    private const MAX_RESULTS = 25;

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
        $type = strtolower(trim(explode(';', $params['content_type'] ?? '')[0]));
        $request = self::read($type, $params['body'] ?? '');
        if ($request instanceof Result) {
            return $request;
        }
        [$keywords, $docType, $format] = $request;
        return $mode === 'secure'
            ? $this->searchSecure($keywords, $docType, Registry::clearance($params['clearance'] ?? null))
            : $this->searchVulnerable($keywords, $docType, $format);
    }

    // @region vulnerable
    // Root cause: validation was written for the JSON and form bodies. The XML body (kept for the old desktop
    // client) skips it, and every format then concatenates the values into the same expression.
    private function searchVulnerable(string $keywords, string $docType, string $format): Result
    {
        if ($format !== 'xml') {
            $invalid = self::validate($keywords, $docType);
            if ($invalid !== null) {
                return $invalid;
            }
        }
        $expression = "/registry/document[@classification!='restricted' and contains(keywords,'" . $keywords . "')"
            . ($docType === '' ? '' : " and type='" . $docType . "'") . ']';
        $nodes = @$this->xpath->query($expression);
        if ($nodes === false) {
            return Result::jsonError(400, 'invalid_request', 'The search could not be completed.', $expression, 'query_error');
        }
        return self::respond($nodes, $expression);
    }
    // @endregion

    // @region secure
    // Defence: one validator for every content type, the values go in only as DOMXPath::quote() literals, and
    // documents above the caller's clearance are removed in code.
    private function searchSecure(string $keywords, string $docType, string $clearance): Result
    {
        $invalid = self::validate($keywords, $docType);
        if ($invalid !== null) {
            return $invalid;
        }
        $expression = "/registry/document[@classification!='restricted' and contains(keywords," . XPathQuote::literal($keywords) . ')'
            . ($docType === '' ? '' : ' and type=' . XPathQuote::literal($docType)) . ']';
        $cleared = array_filter(iterator_to_array($this->xpath->query($expression), false),
            static fn (DOMNode $d): bool => $d instanceof DOMElement && Registry::cleared($d, $clearance));
        return self::respond($cleared, $expression);
    }
    // @endregion

    private static function validate(string $keywords, string $docType): ?Result
    {
        if (preg_match(self::KEYWORDS, $keywords) !== 1) {
            return Result::jsonError(400, 'invalid_keywords',
                'keywords: 1 to 60 letters, digits, spaces, dots, dashes or underscores.', null, 'validation');
        }
        if ($docType !== '' && !in_array($docType, DocumentFeed::TYPES, true)) {
            return Result::jsonError(400, 'invalid_type', 'type is one of ' . implode(', ', DocumentFeed::TYPES) . '.',
                null, 'validation');
        }
        return null;
    }

    /** @return array{0: string, 1: string, 2: string}|Result keywords, type and the body format */
    private static function read(string $contentType, string $body): array|Result
    {
        if ($contentType === 'application/json') {
            $data = json_decode($body, true);
            if (!is_array($data)) {
                return Result::jsonError(400, 'invalid_request', 'The request body is not a JSON object.');
            }
            return [self::str($data['keywords'] ?? ''), self::str($data['type'] ?? ''), 'json'];
        }
        if ($contentType === 'application/x-www-form-urlencoded') {
            parse_str($body, $data);
            return [self::str($data['keywords'] ?? ''), self::str($data['type'] ?? ''), 'form'];
        }
        if ($contentType === 'application/xml' || $contentType === 'text/xml') {
            try {
                $request = Parser::parse($body);
            } catch (XmlRejected $rejected) {
                return Result::jsonError(400, 'invalid_request', $rejected->reason === Parser::REJECT_DOCTYPE
                    ? 'Document type declarations are not allowed.' : 'The request body is not well-formed XML.');
            }
            $root = $request->documentElement;
            if ($root === null || $root->nodeName !== 'search') {
                return Result::jsonError(400, 'invalid_request', 'The XML body must be a search element.');
            }
            return [Registry::text($root, 'keywords'), Registry::text($root, 'type'), 'xml'];
        }
        return Result::jsonError(415, 'unsupported_media_type', 'Send the search as application/json.');
    }

    private static function str(mixed $value): string
    {
        return is_string($value) ? $value : '';
    }

    /** @param iterable<DOMNode> $nodes */
    private static function respond(iterable $nodes, string $expression): Result
    {
        $documents = array_slice(Registry::newestFirst($nodes), 0, self::MAX_RESULTS);
        $items = array_map([Registry::class, 'summary'], $documents);
        return Result::json(200, ['count' => count($items), 'items' => $items], array_column($items, 'id'), $expression);
    }
}
