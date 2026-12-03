<?php

declare(strict_types=1);

namespace NexaCorp\Intranet\Labs;

use DateTimeImmutable;
use DateTimeZone;
use DOMDocument;
use DOMElement;
use DOMXPath;
use Exception;
use NexaCorp\Intranet\GraphQL;
use NexaCorp\Intranet\Registry;
use NexaCorp\Intranet\Result;
use NexaCorp\Intranet\XPathQuote;

/**
 * Workplace GraphQL: Query.validateRetentionRule (gql.validate_retention_rule). The records team checks a retention
 * rule before it is submitted to the Records Centre: the schedule it matches, the documents of the series it would
 * reach and the date of its next review. Every top-level field is an enum or a number; the review date, three
 * levels down (rule.schedule.review.after), is a date or the name of an event in the retention calendar.
 */
final class RetentionRules implements Lab
{
    public const ID = 'graphql-vh-retention-rule-errors';
    public const DATASET = 'registry.xml';
    public const OPS = ['gql.validate_retention_rule'];
    public const SEED = ['disposal_code'];

    public const SEEDED_AUTHORITY = 'DA-2026-07';
    public const MAX_AFTER = 40;
    public const SERIES = ['FIN', 'HR', 'OPS', 'LEGAL', 'CS', 'SALES', 'MKT', 'TECH'];
    public const ACTIONS = ['DESTROY', 'REVIEW', 'TRANSFER_TO_ARCHIVE'];
    public const STARTS = ['CREATED', 'CLOSED', 'LAST_ACTION'];
    private const DATE = '/^\d{4}-\d{2}-\d{2}$/';
    private const EVENT = '/^[a-z][a-z0-9-]{1,39}$/';
    private const INVALID = 'The rule is not valid.';
    private const UNCHECKED = 'The rule could not be checked.';

    private DOMXPath $xpath;

    public function __construct(DOMDocument $document)
    {
        $this->xpath = new DOMXPath($document);
    }

    public static function applySeed(DOMDocument $document, array $seed): void
    {
        foreach ($document->getElementsByTagName('disposal-authority') as $authority) {
            if ($authority instanceof DOMElement && $authority->getAttribute('ref') === self::SEEDED_AUTHORITY) {
                $code = Registry::child($authority, 'code');
                if ($code !== null) {
                    $code->textContent = $seed['disposal_code'] ?? '';
                }
            }
        }
    }

    public function run(string $op, array $params, string $mode): Result
    {
        $rule = GraphQL::args($params)['rule'] ?? null;
        $schedule = is_array($rule) ? ($rule['schedule'] ?? null) : null;
        $years = is_array($schedule) ? ($schedule['years'] ?? null) : null;
        // The top-level fields: generic errors in both builds (the portal has already checked the enums).
        if (!is_array($rule) || !in_array($rule['series'] ?? null, self::SERIES, true)
            || !in_array($rule['action'] ?? null, self::ACTIONS, true) || !is_array($schedule)
            || !is_int($years) || $years < 1 || $years > 100 || !in_array($schedule['from'] ?? null, self::STARTS, true)) {
            return Result::error('validation', self::INVALID);
        }
        $review = $schedule['review'] ?? null;
        $after = is_array($review) ? ($review['after'] ?? null) : null;
        if ($review !== null && !is_string($after)) {
            return Result::error('validation', self::INVALID);
        }

        [$nextReview, $expression] = [null, null];
        if (is_string($after)) {
            $resolved = $mode === 'secure' ? $this->reviewSecure(trim($after)) : $this->reviewVulnerable(trim($after));
            if ($resolved instanceof Result) {
                return $resolved;
            }
            [$nextReview, $expression] = $resolved;
        }
        return GraphQL::data($this->check($rule['series'], $rule['action'], $years, $schedule['from'], $nextReview),
            [], $expression);
    }

    // @region vulnerable
    // Root cause: a review event name is concatenated into the calendar lookup, and whatever the lookup returns is
    // handed to PHP's date parser. When the text is not a date, the parser's own message (which quotes the text) is
    // returned as the error detail. A union in the event name makes the lookup return any node's text, so any value
    // in the registry comes back in that message. The only defences are a length limit and a no-spaces rule.
    /** @return array{0: string, 1: ?string}|Result the next review date and the expression */
    private function reviewVulnerable(string $after): array|Result
    {
        if (mb_strlen($after) > self::MAX_AFTER) {
            return Result::error('validation', 'rule.schedule.review.after: at most 40 characters.');
        }
        if ($after === '' || preg_match('/\s/u', $after) === 1) {
            return Result::error('validation', 'rule.schedule.review.after: a date or an event name, without spaces.');
        }
        if (preg_match(self::DATE, $after) === 1) {
            return self::strictDate($after) ?? Result::error('validation', 'rule.schedule.review.after: not a valid date.');
        }
        $expression = "string(/registry/retention-calendar/event[@name='" . $after . "']/@date)";
        $value = @$this->xpath->evaluate($expression);
        if (!is_string($value)) {
            return Result::error('internal', self::UNCHECKED, $expression);
        }
        if ($value === '') {
            return Result::error('validation', "rule.schedule.review.after: there is no retention calendar event $after.",
                $expression);
        }
        try {
            $date = new DateTimeImmutable($value, new DateTimeZone('UTC'));
        } catch (Exception $e) {
            return Result::error('validation', 'rule.schedule.review.after: the review date could not be read.',
                $expression, $e->getMessage());
        }
        return [$date->format('Y-m-d'), $expression];
    }
    // @endregion

    // @region secure
    // Defence: the value must be a date or an event name (lower-case letters, digits and hyphens); the calendar is
    // read with a constant expression and the name compared in PHP, so the value never becomes part of an
    // expression. Calendar dates are parsed strictly, and no parser message is ever returned to the caller.
    /** @return array{0: string, 1: ?string}|Result */
    private function reviewSecure(string $after): array|Result
    {
        if (preg_match(self::DATE, $after) === 1) {
            return self::strictDate($after) ?? Result::error('validation', 'rule.schedule.review.after: not a valid date.');
        }
        if (preg_match(self::EVENT, $after) !== 1) {
            return Result::error('validation', 'rule.schedule.review.after: a date or an event name, without spaces.');
        }
        $expression = '/registry/retention-calendar/event';
        foreach ($this->xpath->query($expression) as $event) {
            if ($event instanceof DOMElement && $event->getAttribute('name') === $after) {
                $date = self::strictDate($event->getAttribute('date'));
                return $date === null ? Result::error('internal', self::UNCHECKED, $expression) : [$date[0], $expression];
            }
        }
        return Result::error('validation', "rule.schedule.review.after: there is no retention calendar event $after.",
            $expression);
    }
    // @endregion

    /** @return array{0: string, 1: null}|null */
    private static function strictDate(string $text): ?array
    {
        $date = DateTimeImmutable::createFromFormat('!Y-m-d', $text, new DateTimeZone('UTC'));
        return $date !== false && $date->format('Y-m-d') === $text ? [$text, null] : null;
    }

    /**
     * The check itself, the same in both builds: the series' schedule (constant expressions, compared in PHP) and
     * how many registry documents the series' department owns.
     *
     * @return array<string, mixed>
     */
    private function check(string $series, string $action, int $years, string $from, ?string $nextReview): array
    {
        $schedule = null;
        foreach ($this->xpath->query('/registry/retention-calendar/schedule') as $candidate) {
            if ($candidate instanceof DOMElement && $candidate->getAttribute('series') === $series) {
                $schedule = $candidate;
            }
        }
        $warnings = [];
        $valid = true;
        if ($schedule !== null) {
            $code = $schedule->getAttribute('code');
            $minimum = (int) $schedule->getAttribute('years');
            if ($years < $minimum) {
                $valid = false;
                $warnings[] = "$series records are kept for at least $minimum years under schedule $code.";
            }
            if ($schedule->getAttribute('start') !== $from) {
                $warnings[] = "Schedule $code counts the period from " . $schedule->getAttribute('start') . '.';
            }
            if ($schedule->getAttribute('action') !== $action) {
                $warnings[] = "Schedule $code ends with " . $schedule->getAttribute('action') . '.';
            }
        }
        $count = (int) $this->xpath->evaluate('count(/registry/document[department=' . XPathQuote::literal($series) . '])');
        return [
            'valid' => $valid,
            'series' => $series,
            'action' => $action,
            'schedule' => $schedule?->getAttribute('code'),
            'recordsAffected' => $count,
            'nextReview' => $nextReview,
            'warnings' => $warnings,
        ];
    }
}
