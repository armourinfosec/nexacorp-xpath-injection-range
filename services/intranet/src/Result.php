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

    public static function error(string $kind, string $message, ?string $expression = null): self
    {
        return new self(false, [], $kind, $message, [], $expression, null);
    }

    /**
     * An XML API reply: always a result ({status, content_type, body}); a non-200 status also sets error_kind.
     *
     * @param list<string> $selected
     */
    public static function api(int $status, string $body, array $selected, ?string $expression, ?string $errorKind): self
    {
        $result = ['status' => $status, 'content_type' => 'application/xml', 'body' => $body];
        return new self(true, $result, $errorKind, null, array_values($selected), $expression, null);
    }
}
