<?php

declare(strict_types=1);

namespace NexaCorp\Intranet;

/**
 * The service side of the Workplace GraphQL resolvers (PLAN §13, labs 36, 40 and 41). The portal calls a `gql.`
 * operation with params {args, parent}: the field's arguments and the parent object as JSON values. The server
 * turns both into JSON text before the usual parameter checks (which accept scalars only) and adds the caller's
 * id and clearance from the actor. The operation answers {"data": <the field's value>}; an error becomes a
 * GraphQL error on that field.
 */
final class GraphQL
{
    public const PREFIX = 'gql.';

    /** The params a gql operation carries as JSON text (allowed past 512 characters; the body is capped at 64 KB). */
    public const JSON_PARAMS = ['args', 'parent'];

    /**
     * The params of a gql operation as the parameter checks expect them: args and parent as JSON text, the actor
     * as its id, its employee id (empty for other callers) and its clearance (what the portal's own pages would
     * grant the same person).
     */
    public static function params(mixed $raw, mixed $actor): mixed
    {
        if (!is_array($raw) || ($raw !== [] && array_is_list($raw))) {
            return $raw;
        }
        foreach (self::JSON_PARAMS as $name) {
            $value = $raw[$name] ?? ($name === 'args' ? [] : null);
            if ($value !== null && !is_array($value)) {
                return [$name => [$value]];   // refused by the parameter checks: not an object
            }
            $raw[$name] = (string) json_encode($value, JSON_UNESCAPED_SLASHES | JSON_UNESCAPED_UNICODE);
        }
        $raw['actor'] = is_array($actor) && is_string($actor['id'] ?? null) ? $actor['id'] : '';
        $raw['employee'] = is_array($actor) && ($actor['kind'] ?? null) === 'employee'
            && is_string($actor['employee'] ?? null) ? $actor['employee'] : '';
        $raw['clearance'] = self::clearance($actor);
        return $raw;
    }

    /** Mirrors the portal (nexacorp/auth.py clearance()): executives restricted, managers confidential. */
    public static function clearance(mixed $actor): string
    {
        if (!is_array($actor) || ($actor['kind'] ?? null) !== 'employee') {
            return 'public';
        }
        $roles = is_array($actor['roles'] ?? null) ? $actor['roles'] : [];
        if (in_array('executive', $roles, true)) {
            return 'restricted';
        }
        return in_array('manager', $roles, true) ? 'confidential' : 'internal';
    }

    /** @param array<string, string> $params @return array<string, mixed> the field's arguments */
    public static function args(array $params): array
    {
        return self::object($params['args'] ?? null);
    }

    /** @param array<string, string> $params @return array<string, mixed> the parent object ([] at the root) */
    public static function parent(array $params): array
    {
        return self::object($params['parent'] ?? null);
    }

    /**
     * @param list<string> $selected business ids returned to the caller
     * @param array{type: string, object: string}|null $event
     */
    public static function data(mixed $value, array $selected = [], ?string $expression = null, ?array $event = null): Result
    {
        return Result::ok(['data' => $value], $selected, $expression, $event);
    }

    /** @return array<string, mixed> */
    private static function object(?string $json): array
    {
        $value = $json === null ? null : json_decode($json, true, 16);
        return is_array($value) ? $value : [];
    }
}
