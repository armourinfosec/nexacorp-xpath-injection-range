<?php

declare(strict_types=1);

namespace NexaCorp\Intranet\Labs;

use DOMDocument;
use DOMElement;
use DOMXPath;
use NexaCorp\Intranet\Registry;
use NexaCorp\Intranet\Result;
use NexaCorp\Intranet\XPathQuote;

/**
 * REST v2 document feed (rest.documents_feed): GET /api/v2/documents?type=policy&limit=20, then
 * GET /api/v2/documents?cursor=<next>. The cursor is base64url JSON {"t": type, "o": offset}.
 * The release endpoint for restricted documents (rest.documents_release): POST /api/v2/documents/{id}/release.
 */
final class DocumentFeed implements Lab
{
    public const ID = 'rest-document-feed-cursor';
    public const DATASET = 'registry.xml';
    public const OPS = ['rest.documents_feed', 'rest.documents_release'];
    public const SEED = ['release_code'];
    public const TYPES = ['policy', 'procedure', 'guide', 'minutes', 'report', 'template', 'notice', 'contract'];

    private const RELEASED_DOCUMENT = 'DOC-2026-0064';
    private const MAX_LIMIT = 50;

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
        if ($op === 'rest.documents_release') {
            return $this->release($params['id'] ?? '', $params['body'] ?? '');
        }
        $limit = (int) (($params['limit'] ?? '') !== '' ? $params['limit'] : 20);
        if ($limit < 1 || $limit > self::MAX_LIMIT) {
            return Result::jsonError(400, 'invalid_limit', 'limit is between 1 and ' . self::MAX_LIMIT . '.');
        }
        if (($params['cursor'] ?? '') !== '') {
            $state = self::decodeCursor($params['cursor']);
            if ($state === null) {
                return Result::jsonError(400, 'invalid_cursor', 'The cursor is not valid.');
            }
        } else {
            $state = ['t' => $params['type'] ?? '', 'o' => 0];
            if (!in_array($state['t'], self::TYPES, true)) {
                return Result::jsonError(400, 'invalid_type', 'type is one of ' . implode(', ', self::TYPES) . '.');
            }
        }
        $page = $mode === 'secure' ? $this->pageSecure($state) : $this->pageVulnerable($state);
        if ($page instanceof Result) {
            return $page;
        }
        [$expression, $nodes, $type, $offset] = $page;
        $documents = Registry::newestFirst($nodes);
        $slice = array_slice($documents, $offset, $limit);
        $items = array_map([Registry::class, 'summary'], $slice);
        $more = $offset + $limit < count($documents);
        $payload = ['type' => $type, 'items' => $items, 'next' => $more ? self::encodeCursor($type, $offset + $limit) : null];
        return Result::json(200, $payload, array_column($items, 'id'), $expression);
    }

    // @region vulnerable
    // Root cause: the type query parameter is checked against the list, but the type carried in a cursor is
    // trusted because "the server wrote it". It is base64 JSON that any client can decode, edit and re-encode.
    /** @param array{t: string, o: int} $state */
    private function pageVulnerable(array $state): array
    {
        $expression = "/registry/document[type='" . $state['t'] . "' and @classification!='restricted']";
        $nodes = @$this->xpath->query($expression);
        return [$expression, $nodes === false ? [] : $nodes, $state['t'], $state['o']]; // a broken query lists nothing
    }
    // @endregion

    // @region secure
    // Defence: a cursor is input like any other: its fields are validated again, and the type goes in only as a
    // DOMXPath::quote() literal.
    /** @param array{t: string, o: int} $state */
    private function pageSecure(array $state): array|Result
    {
        if (!in_array($state['t'], self::TYPES, true) || $state['o'] < 0) {
            return Result::jsonError(400, 'invalid_cursor', 'The cursor is not valid.');
        }
        $expression = '/registry/document[type=' . XPathQuote::literal($state['t']) . " and @classification!='restricted']";
        return [$expression, $this->xpath->query($expression), $state['t'], $state['o']];
    }
    // @endregion

    public static function encodeCursor(string $type, int $offset): string
    {
        return rtrim(strtr(base64_encode((string) json_encode(['t' => $type, 'o' => $offset])), '+/', '-_'), '=');
    }

    /** @return array{t: string, o: int}|null */
    public static function decodeCursor(string $cursor): ?array
    {
        $json = base64_decode(strtr($cursor, '-_', '+/'), true);
        $state = $json === false ? null : json_decode($json, true);
        if (!is_array($state) || !is_string($state['t'] ?? null) || !is_int($state['o'] ?? null)) {
            return null;
        }
        return ['t' => $state['t'], 'o' => $state['o']];
    }

    /** Release a restricted document with its release code (rate limited by the server). */
    private function release(string $id, string $body): Result
    {
        $request = json_decode($body, true);
        $code = is_array($request) && is_string($request['code'] ?? null) ? trim($request['code']) : '';
        if ($code === '') {
            return Result::jsonError(400, 'invalid_request', 'Send {"code": "<release code>"}.', null, 'validation');
        }
        $expression = '/registry/document';
        $document = Registry::byId($this->xpath->query($expression), $id);
        if ($document === null || $document->getAttribute('classification') !== 'restricted') {
            return Result::jsonError(404, 'not_found', "We couldn't find that document.", $expression, 'not_found');
        }
        $expected = Registry::child($document, 'release')?->getAttribute('code') ?? '';
        if ($expected === '' || !hash_equals($expected, $code)) {
            return Result::jsonError(403, 'invalid_code', "That release code isn't valid.", $expression, 'invalid_code');
        }
        return Result::json(200, ['document' => Registry::full($document)], [$id], $expression, null,
            ['type' => 'document.released', 'object' => $id]);
    }
}
