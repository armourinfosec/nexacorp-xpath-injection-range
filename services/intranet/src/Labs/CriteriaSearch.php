<?php

declare(strict_types=1);

namespace NexaCorp\Intranet\Labs;

use DOMDocument;
use DOMElement;
use DOMNode;
use DOMXPath;
use NexaCorp\Intranet\GraphQL;
use NexaCorp\Intranet\Parser;
use NexaCorp\Intranet\Registry;
use NexaCorp\Intranet\Result;
use NexaCorp\Intranet\XmlRejected;
use NexaCorp\Intranet\XPathQuote;

/**
 * Workplace GraphQL: Query.searchDocuments (gql.search_documents). The XMLCriteria scalar carries the search
 * document of the old desktop client, <criteria><keywords>…</keywords></criteria>, as text; the service reads it
 * with the hardened parser. The caller sees documents up to their clearance.
 */
final class CriteriaSearch implements Lab
{
    public const ID = 'graphql-xml-criteria-scalar';
    public const DATASET = 'registry.xml';
    public const OPS = ['gql.search_documents'];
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
        $criteria = GraphQL::args($params)['criteria'] ?? null;
        if (!is_string($criteria) || trim($criteria) === '') {
            return Result::error('validation', 'criteria: a <criteria> document is required.');
        }
        $clearance = Registry::clearance($params['clearance'] ?? null);
        return $mode === 'secure' ? $this->searchSecure($criteria, $clearance) : $this->searchVulnerable($criteria, $clearance);
    }

    // @region vulnerable
    // Root cause: the desktop client's filter checks the raw scalar text for a quote and the words or / and. The
    // parser decodes character references (&#39;, &#111;) and entities (&apos;) after that check, so the value that
    // is concatenated into the literal is not the text that was checked.
    private function searchVulnerable(string $criteria, string $clearance): Result
    {
        if (self::suspicious($criteria)) {
            return Result::error('validation', 'criteria: the search text contains characters that are not allowed.');
        }
        $keywords = self::keywords($criteria);
        if ($keywords instanceof Result) {
            return $keywords;
        }
        $expression = '/registry/document[' . self::scope($clearance) . " and contains(keywords,'" . $keywords . "')]";
        $nodes = @$this->xpath->query($expression);
        if ($nodes === false) {
            return Result::error('query_error', 'The search could not be completed.', $expression);
        }
        return self::respond($nodes, $expression);
    }

    /** The 2016 desktop-client rule: no quote, and no " or " or " and ", anywhere in the criteria text. */
    private static function suspicious(string $criteria): bool
    {
        return str_contains($criteria, "'") || stripos($criteria, ' or ') !== false || stripos($criteria, ' and ') !== false;
    }
    // @endregion

    // @region secure
    // Defence: the keywords are checked after parsing, on the decoded value whatever syntax carried it, enter the
    // expression only as a DOMXPath::quote() literal, and documents above the caller's clearance are removed in
    // code as well.
    private function searchSecure(string $criteria, string $clearance): Result
    {
        $keywords = self::keywords($criteria);
        if ($keywords instanceof Result) {
            return $keywords;
        }
        if (preg_match(self::KEYWORDS, $keywords) !== 1) {
            return Result::error('validation', 'criteria: keywords are 1 to 60 letters, digits, spaces, dots, dashes or underscores.');
        }
        $expression = '/registry/document[' . self::scope($clearance) . ' and contains(keywords,'
            . XPathQuote::literal($keywords) . ')]';
        $visible = array_filter(iterator_to_array($this->xpath->query($expression), false),
            static fn (DOMNode $d): bool => $d instanceof DOMElement && Registry::cleared($d, $clearance));
        return self::respond($visible, $expression);
    }
    // @endregion

    /** The keywords of a <criteria> document, read with the hardened parser (no DOCTYPE, no entities, UTF-8). */
    private static function keywords(string $criteria): string|Result
    {
        try {
            $root = Parser::parse($criteria)->documentElement;
        } catch (XmlRejected $rejected) {
            return Result::error('validation', 'criteria: ' . $rejected->getMessage());
        }
        if ($root->localName !== 'criteria' || $root->namespaceURI !== null) {
            return Result::error('validation', 'criteria: the root element must be <criteria>.');
        }
        $keywords = trim(Registry::child($root, 'keywords')?->textContent ?? '');
        if ($keywords === '') {
            return Result::error('validation', 'criteria: <keywords> is required.');
        }
        return $keywords;
    }

    /** The caller's clearance as a predicate: every classification up to theirs. */
    private static function scope(string $clearance): string
    {
        $levels = array_keys(array_filter(Registry::CLEARANCE,
            static fn (int $level): bool => $level <= Registry::CLEARANCE[$clearance]));
        return '(' . implode(' or ', array_map(static fn (string $c): string => "@classification='" . $c . "'", $levels)) . ')';
    }

    /** @param iterable<DOMNode> $nodes */
    private static function respond(iterable $nodes, string $expression): Result
    {
        $documents = array_map([Registry::class, 'summary'], array_slice(Registry::newestFirst($nodes), 0, self::MAX_RESULTS));
        return GraphQL::data($documents, array_column($documents, 'id'), $expression);
    }
}
