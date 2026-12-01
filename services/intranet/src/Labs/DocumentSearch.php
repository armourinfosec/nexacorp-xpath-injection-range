<?php

declare(strict_types=1);

namespace NexaCorp\Intranet\Labs;

use DOMDocument;
use DOMXPath;
use NexaCorp\Intranet\Registry;
use NexaCorp\Intranet\Result;
use NexaCorp\Intranet\XPathQuote;

/** Document registry search, and the release form for restricted documents. */
final class DocumentSearch implements Lab
{
    public const ID = 'blind-document-search';
    public const DATASET = 'registry.xml';
    public const OPS = ['documents.search', 'documents.release'];
    public const SEED = ['release_code'];

    private const RELEASED_DOCUMENT = 'DOC-2026-0187';

    private DOMXPath $xpath;

    public function __construct(DOMDocument $document)
    {
        $this->xpath = new DOMXPath($document);
    }

    public static function applySeed(DOMDocument $document, array $seed): void
    {
        $registry = new DOMXPath($document);
        $target = Registry::byId($registry->query('/registry/document'), self::RELEASED_DOCUMENT);
        $release = $target === null ? null : Registry::child($target, 'release');
        $release?->setAttribute('code', $seed['release_code'] ?? '');
    }

    public function run(string $op, array $params, string $mode): Result
    {
        if ($op === 'documents.release') {
            return $this->release($params['id'] ?? '', $params['code'] ?? '');
        }
        $q = $params['q'] ?? '';
        [$expression, $nodes] = $mode === 'secure' ? $this->searchSecure($q) : $this->searchVulnerable($q);
        $documents = Registry::listing($nodes, Registry::clearance($params['clearance'] ?? null));
        return Result::ok(['documents' => $documents], array_column($documents, 'id'), $expression);
    }

    // @region vulnerable
    // Root cause: q is concatenated into the predicate, so it can test any node in the registry. The results
    // are filtered by clearance afterwards, but whether anything is listed still leaks the answer.
    private function searchVulnerable(string $q): array
    {
        $expression = "/registry/document[contains(concat(title,' ',keywords),'" . $q . "')]";
        $nodes = $this->xpath->query($expression); // a broken query simply lists nothing
        return [$expression, $nodes === false ? [] : $nodes];
    }
    // @endregion

    // @region secure
    // Defence: the expression is fixed and q goes in only as a literal made by DOMXPath::quote().
    // Authorisation of the results stays in code.
    private function searchSecure(string $q): array
    {
        $expression = "/registry/document[contains(concat(title,' ',keywords)," . XPathQuote::literal($q) . ")]";
        return [$expression, $this->xpath->query($expression)];
    }
    // @endregion

    /** Release form (rate limited by the server): the document is found by a constant expression. */
    private function release(string $id, string $code): Result
    {
        $expression = '/registry/document';
        $document = Registry::byId($this->xpath->query($expression), $id);
        if ($document === null || $document->getAttribute('classification') !== 'restricted') {
            return Result::error('not_found', "We couldn't find that document.", $expression);
        }
        $expected = Registry::child($document, 'release')?->getAttribute('code') ?? '';
        if ($expected === '' || !hash_equals($expected, trim($code))) {
            return Result::error('invalid_code', "That release code isn't valid.", $expression);
        }
        return Result::ok(['document' => Registry::full($document)], [$id], $expression,
            ['type' => 'document.released', 'object' => $id]);
    }
}
