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
 * Documents XML API: POST <documentSearch><keywords>…</keywords><classification>…</classification></documentSearch>,
 * answered with <documentSearchResponse count="N"><document …/>…</documentSearchResponse>.
 */
final class DocumentApi implements Lab
{
    public const ID = 'api-document-search';
    public const DATASET = 'registry.xml';
    public const OPS = ['api.documents_search'];
    public const SEED = [];

    public const SCHEMA = __DIR__ . '/../../schemas/document-search.xsd';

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
        $body = $params['body'] ?? '';
        if (strlen($body) > Parser::MAX_BODY_BYTES) {
            return self::reject('request-too-large', 'The request is too large.', 413);
        }
        return $mode === 'secure'
            ? $this->searchSecure($body, Registry::clearance($params['clearance'] ?? null))
            : $this->searchVulnerable($body);
    }

    // @region vulnerable
    // Root cause: the inspection looks at the raw bytes, but the parser decodes &apos; and &#111; before the
    // keywords are concatenated into the XPath.
    private function searchVulnerable(string $body): Result
    {
        if (preg_match("/'|\bor\b|\band\b|\|/i", $body) === 1) {
            return self::reject('request-rejected', 'The request contains characters or words that are not allowed.');
        }
        $request = $this->read($body, false);
        if ($request instanceof Result) {
            return $request;
        }
        [$keywords, $classification] = $request;
        if (!in_array($classification, ['public', 'internal'], true)) {
            return self::reject('invalid-request', 'Classification must be public or internal.');
        }
        $expression = "/registry/document[@classification='" . $classification
            . "' and contains(keywords,'" . $keywords . "')]";
        $nodes = $this->xpath->query($expression);
        if ($nodes === false) {
            return self::reject('query-failed', 'The search could not be completed.', 400, $expression, 'query_error');
        }
        return self::respond($nodes, $expression);
    }
    // @endregion

    // @region secure
    // Defence: the decoded request is validated against a local XSD, values go in only as DOMXPath::quote()
    // literals, and documents above the caller's clearance are removed in code.
    private function searchSecure(string $body, string $clearance): Result
    {
        $request = $this->read($body, true);
        if ($request instanceof Result) {
            return $request;
        }
        [$keywords, $classification] = $request;
        $expression = '/registry/document[@classification=' . XPathQuote::literal($classification)
            . ' and contains(keywords,' . XPathQuote::literal($keywords) . ')]';
        $cleared = array_filter(iterator_to_array($this->xpath->query($expression), false),
            static fn (DOMNode $document): bool => $document instanceof DOMElement && Registry::cleared($document, $clearance));
        return self::respond($cleared, $expression);
    }
    // @endregion

    /**
     * Hardened parse (both modes), then the two fields as decoded text. With $validate, the request must also
     * match schemas/document-search.xsd, which is read from the image and never from the request.
     *
     * @return array{0: string, 1: string}|Result
     */
    private function read(string $body, bool $validate): array|Result
    {
        try {
            $request = Parser::parse($body);
        } catch (XmlRejected $rejected) {
            return match ($rejected->reason) {
                Parser::REJECT_TOO_LARGE => self::reject('request-too-large', 'The request is too large.', 413),
                Parser::REJECT_DOCTYPE => self::reject('invalid-request', 'Document type declarations are not allowed.'),
                Parser::REJECT_ENCODING => self::reject('invalid-request', 'The request must be encoded as UTF-8.'),
                Parser::REJECT_XINCLUDE => self::reject('invalid-request', 'XInclude is not supported.'),
                default => self::reject('invalid-request', 'The request is not well-formed XML.'),
            };
        }
        if ($validate) {
            $valid = $request->schemaValidateSource((string) file_get_contents(self::SCHEMA));
            libxml_clear_errors();
            if (!$valid) {
                return self::reject('invalid-request', 'The request does not match the documentSearch schema.');
            }
        }
        $root = $request->documentElement;
        if ($root === null || $root->nodeName !== 'documentSearch') {
            return self::reject('invalid-request', 'The request must be a documentSearch element.');
        }
        return [Registry::text($root, 'keywords'), Registry::text($root, 'classification')];
    }

    /** @param iterable<DOMNode> $nodes */
    private static function respond(iterable $nodes, string $expression): Result
    {
        $documents = array_slice(Registry::newestFirst($nodes), 0, Registry::MAX_RESULTS);
        $response = new DOMDocument('1.0', 'UTF-8');
        $root = $response->appendChild($response->createElement('documentSearchResponse'));
        $root->setAttribute('count', (string) count($documents));
        foreach ($documents as $document) {
            $item = $root->appendChild($response->createElement('document'));
            $item->setAttribute('id', $document->getAttribute('id'));
            $item->setAttribute('classification', $document->getAttribute('classification'));
            foreach (['title', 'owner', 'updated', 'summary'] as $field) {
                $item->appendChild($response->createElement($field))
                    ->appendChild($response->createTextNode(Registry::text($document, $field)));
            }
        }
        $ids = array_map(static fn (DOMElement $d): string => $d->getAttribute('id'), $documents);
        return Result::api(200, (string) $response->saveXML(), $ids, $expression, null);
    }

    private static function reject(string $code, string $message, int $status = 400, ?string $expression = null,
                                   string $errorKind = 'bad_request'): Result
    {
        $response = new DOMDocument('1.0', 'UTF-8');
        $error = $response->appendChild($response->createElement('error'));
        $error->setAttribute('code', $code);
        $error->appendChild($response->createTextNode($message));
        return Result::api($status, (string) $response->saveXML(), [], $expression, $errorKind);
    }
}
