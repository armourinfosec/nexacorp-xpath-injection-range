<?php

declare(strict_types=1);

namespace NexaCorp\Intranet;

/** The outcome of one operation, before the server wraps it in the {ok, result|error, meta} envelope. */
final class Result
{
    /**
     * @param array<string, mixed>       $result
     * @param list<string>               $selected business ids returned to the caller
     * @param array{type: string, object: string}|null $event
     */
    private function __construct(
        public readonly bool $ok,
        public readonly array $result,
        public readonly ?string $errorKind,
        public readonly ?string $message,
        public readonly array $selected,
        public readonly ?string $expression,
        public readonly ?array $event,
        public readonly ?string $detail = null,
    ) {
    }

    /**
     * @param array<string, mixed> $result
     * @param list<string>         $selected
     * @param array{type: string, object: string}|null $event
     */
    public static function ok(array $result, array $selected, ?string $expression, ?array $event = null): self
    {
        return new self(true, $result, null, null, array_values($selected), $expression, $event);
    }

    /** $detail, when given, goes back to the caller as error.detail (a GraphQL error's extensions.detail). */
    public static function error(string $kind, string $message, ?string $expression = null, ?string $detail = null): self
    {
        return new self(false, [], $kind, $message, [], $expression, null, $detail);
    }

    /**
     * An XML API reply: always a result ({status, content_type, body}); a non-200 status also sets error_kind.
     *
     * @param list<string> $selected
     */
    /**
     * A REST v2 reply (PLAN §13): a JSON body the portal relays unchanged; a non-2xx status also sets error_kind.
     *
     * @param array<string, mixed> $payload
     * @param list<string>         $selected
     * @param array{type: string, object: string}|null $event
     */
    public static function json(int $status, array $payload, array $selected = [], ?string $expression = null,
                                ?string $errorKind = null, ?array $event = null): self
    {
        $body = json_encode($payload, JSON_UNESCAPED_SLASHES | JSON_UNESCAPED_UNICODE | JSON_INVALID_UTF8_SUBSTITUTE);
        $result = ['status' => $status, 'content_type' => 'application/json', 'body' => (string) $body];
        return new self(true, $result, $errorKind, null, array_values($selected), $expression, $event);
    }

    /** A REST v2 error reply: {"error": {"code", "message"}}. */
    public static function jsonError(int $status, string $code, string $message, ?string $expression = null,
                                     string $errorKind = 'bad_request'): self
    {
        return self::json($status, ['error' => ['code' => $code, 'message' => $message]], [], $expression, $errorKind);
    }

    /**
     * A SOAP reply (PLAN §13): the whole envelope, which the portal relays unchanged with its status and content
     * type. A fault also sets error_kind.
     *
     * @param list<string> $selected
     * @param array{type: string, object: string}|null $event
     */
    public static function soap(int $status, string $contentType, string $body, array $selected = [],
                                ?string $expression = null, ?string $errorKind = null, ?array $event = null): self
    {
        $result = ['status' => $status, 'content_type' => $contentType, 'body' => $body];
        return new self(true, $result, $errorKind, null, array_values($selected), $expression, $event);
    }

    public static function api(int $status, string $body, array $selected, ?string $expression, ?string $errorKind): self
    {
        $result = ['status' => $status, 'content_type' => 'application/xml', 'body' => $body];
        return new self(true, $result, $errorKind, null, array_values($selected), $expression, null);
    }
}
