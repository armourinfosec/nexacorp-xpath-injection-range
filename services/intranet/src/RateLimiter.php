<?php

declare(strict_types=1);

namespace NexaCorp\Intranet;

/**
 * Release and unlock forms: 10 attempts per 5 minutes per lab and form, in both modes. Every attempt counts,
 * right or wrong. A lab reset clears the counters.
 */
final class RateLimiter
{
    public const LIMIT = 10;
    public const WINDOW_SECONDS = 300;

    public function __construct(private readonly Store $store)
    {
    }

    /** Records an attempt. False when the limit was already reached (the refused attempt is not recorded). */
    public function attempt(string $lab, string $action): bool
    {
        $now = $this->store->now();
        return $this->store->withCounters($lab, static function (array $counters) use ($action, $now): array {
            $recent = array_values(array_filter(
                is_array($counters[$action] ?? null) ? $counters[$action] : [],
                static fn (mixed $time): bool => is_int($time) && $time > $now - self::WINDOW_SECONDS,
            ));
            if (count($recent) >= self::LIMIT) {
                $counters[$action] = $recent;
                return [$counters, false];
            }
            $recent[] = $now;
            $counters[$action] = $recent;
            return [$counters, true];
        });
    }

    public function clear(string $lab): void
    {
        $this->store->clearCounters($lab);
    }
}
