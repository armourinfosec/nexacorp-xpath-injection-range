<?php

declare(strict_types=1);

namespace NexaCorp\Intranet\Labs;

use DOMDocument;
use DOMElement;
use DOMNodeList;
use DOMXPath;
use NexaCorp\Intranet\GraphQL;
use NexaCorp\Intranet\Registry;
use NexaCorp\Intranet\Result;
use NexaCorp\Intranet\XPathQuote;

/**
 * Workplace GraphQL: Query.document (gql.document) and Document.metadata (gql.document_metadata). The web client
 * reads documents by id; the metadata field is in the schema for the records integration, and the client never
 * asks for it. Documents above the caller's clearance resolve to null.
 */
final class DocumentMetadata implements Lab
{
    public const ID = 'graphql-document-metadata';
    public const DATASET = 'registry.xml';
    public const OPS = ['gql.document', 'gql.document_metadata'];
    public const SEED = ['release_code'];

    /** The metadata the registry exports for every document. */
    public const KEYS = ['language', 'audience', 'format', 'pages', 'source', 'review-cycle'];

    private const RELEASED_DOCUMENT = 'DOC-2026-0006';
    private const ID_FORMAT = '/^DOC-\d{4}-\d{4}$/';

    private DOMXPath $xpath;

    public function __construct(DOMDocument $document)
    {
        $this->xpath = new DOMXPath($document);
    }

    public static function applySeed(DOMDocument $document, array $seed): void
    {
        $target = Registry::byId((new DOMXPath($document))->query('/registry/document'), self::RELEASED_DOCUMENT);
        ($target === null ? null : Registry::child($target, 'release'))?->setAttribute('code', $seed['release_code'] ?? '');
    }

    public function run(string $op, array $params, string $mode): Result
    {
        $clearance = Registry::clearance($params['clearance'] ?? null);
        $args = GraphQL::args($params);
        if ($op === 'gql.document') {
            $id = $args['id'] ?? null;
            [$document, $expression] = $this->visible(is_string($id) ? $id : '', $clearance);
            return $document === null
                ? GraphQL::data(null, [], $expression)
                : GraphQL::data(Registry::summary($document), [$document->getAttribute('id')], $expression);
        }
        $parent = GraphQL::parent($params)['id'] ?? null;
        [$document] = $this->visible(is_string($parent) ? $parent : '', $clearance);
        if ($document === null) {
            return GraphQL::data(null);
        }
        $key = $args['key'] ?? null;
        if (!is_string($key) || trim($key) === '') {
            return Result::error('validation', 'key: a metadata key is required.');
        }
        return $mode === 'secure' ? $this->metadataSecure($document, trim($key)) : $this->metadataVulnerable($document, trim($key));
    }

    // @region vulnerable
    // Root cause: the key is pasted into a location path that is evaluated from the document element. A key is
    // meant to name one child of <metadata>, but any path fits: ../.. leaves the metadata block and the document,
    // and the rest of the path can read any node of the registry.
    private function metadataVulnerable(DOMElement $document, string $key): Result
    {
        $expression = 'string(metadata/' . $key . ')';
        $value = @$this->xpath->evaluate($expression, $document);
        if ($value === false) {
            return Result::error('query_error', 'The metadata could not be read.', $expression);
        }
        return self::value($document, $value, $expression);
    }
    // @endregion

    // @region secure
    // Defence: the key must be one of the exported metadata keys, and it reaches the expression only as a
    // DOMXPath::quote() literal compared with name(), so it can never become part of the path.
    private function metadataSecure(DOMElement $document, string $key): Result
    {
        if (!in_array($key, self::KEYS, true)) {
            return Result::error('validation', 'key: unknown metadata key. Known keys: ' . implode(', ', self::KEYS) . '.');
        }
        $expression = 'string(metadata/*[name()=' . XPathQuote::literal($key) . '])';
        return self::value($document, $this->xpath->evaluate($expression, $document), $expression);
    }
    // @endregion

    /**
     * The document with that id, if the caller is cleared for it. The id is checked and quoted in both builds.
     *
     * @return array{0: ?DOMElement, 1: ?string}
     */
    private function visible(string $id, string $clearance): array
    {
        if (preg_match(self::ID_FORMAT, $id) !== 1) {
            return [null, null];
        }
        $expression = '/registry/document[@id=' . XPathQuote::literal($id) . ']';
        $document = $this->xpath->query($expression)->item(0);
        $visible = $document instanceof DOMElement && Registry::cleared($document, $clearance) ? $document : null;
        return [$visible, $expression];
    }

    /** An XPath value as the field's String (null when empty), XPath 1.0 string() rules for the other types. */
    private static function value(DOMElement $document, mixed $value, string $expression): Result
    {
        $text = match (true) {
            $value instanceof DOMNodeList => (string) ($value->item(0)?->textContent ?? ''),
            is_bool($value) => $value ? 'true' : 'false',
            is_float($value) && is_finite($value) && floor($value) === $value => (string) (int) $value,
            default => (string) $value,
        };
        return GraphQL::data($text === '' ? null : $text, [$document->getAttribute('id')], $expression);
    }
}
