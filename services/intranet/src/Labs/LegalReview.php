<?php

declare(strict_types=1);

namespace NexaCorp\Intranet\Labs;

use DOMDocument;
use DOMElement;
use DOMNode;
use DOMXPath;
use NexaCorp\Intranet\GraphQL;
use NexaCorp\Intranet\Registry;
use NexaCorp\Intranet\Result;
use NexaCorp\Intranet\XPathQuote;

/**
 * Legal Hub matter reviews for the e-discovery desktop client (Workplace GraphQL):
 *
 *   gql.issue_reviewer_pass   Mutation.issueReviewerPass(reviewer, badge), deprecated: a reviewer's day pass, for
 *                             their employee id and the number on their Legal Hub badge
 *   gql.review_queue          Query.reviewQueue(pass, matter): the pass holder's matters, without sealed ones
 *
 * Badge numbers and the sealed matter's access code are written on every reset; passes are signed with the
 * reviewers' badges, so they change with every reset too.
 */
final class LegalReview implements Lab
{
    public const ID = 'graphql-ins-legal-reviewer-pass';
    public const DATASET = 'registry.xml';
    public const OPS = ['gql.issue_reviewer_pass', 'gql.review_queue'];
    public const SEED = ['reviewer_badge', 'access_code'];

    public const SEEDED_MATTER = 'LM-2026-031';
    public const BADGE_HOLDER = 'E1005';
    public const MAX_BADGE = 64;
    public const MAX_MATTER = 60;
    private const REVIEWER = '/^E\d{4}$/';
    private const BADGE = '/^\d{6}$/';
    private const PASS = '/^RVP-[0-9A-F]{16}$/';
    private const MATTER = '/^[A-Z0-9-]{0,20}$/';
    private const WRONG_BADGE = 'The badge number is not correct for this reviewer.';

    private DOMXPath $xpath;
    private string $key;

    public function __construct(DOMDocument $document)
    {
        $this->xpath = new DOMXPath($document);
        $badges = [];
        foreach ($document->getElementsByTagName('badge') as $badge) {
            $badges[] = trim($badge->textContent);
        }
        $this->key = in_array('', $badges, true) ? '' : implode('|', $badges);
    }

    public static function applySeed(DOMDocument $document, array $seed): void
    {
        $badge = $seed['reviewer_badge'] ?? '';
        foreach ($document->getElementsByTagName('reviewer') as $reviewer) {
            if (!$reviewer instanceof DOMElement || $badge === '') {
                continue;
            }
            $employee = $reviewer->getAttribute('employee');
            $value = $employee === self::BADGE_HOLDER ? $badge : self::derivedBadge($badge, $employee);
            Registry::child($reviewer, 'badge')?->appendChild($document->createTextNode($value));
        }
        foreach ($document->getElementsByTagName('matter') as $matter) {
            if ($matter instanceof DOMElement && $matter->getAttribute('ref') === self::SEEDED_MATTER) {
                Registry::child($matter, 'access-code')?->appendChild($document->createTextNode($seed['access_code'] ?? ''));
            }
        }
    }

    /** The other reviewers' badges: six digits derived from the seeded one, so none is in the dataset file. */
    private static function derivedBadge(string $seed, string $employee): string
    {
        return str_pad((string) (hexdec(substr(hash('sha256', $seed . '|' . $employee), 0, 12)) % 1000000), 6, '0',
            STR_PAD_LEFT);
    }

    public function run(string $op, array $params, string $mode): Result
    {
        $args = GraphQL::args($params);
        if ($this->key === '') {
            return Result::error('unavailable', 'Legal Hub is not available. Try again in a few minutes.');
        }
        return $op === 'gql.issue_reviewer_pass' ? $this->issue($args, $mode) : $this->queue($args, $mode);
    }

    /** @param array<string, mixed> $args */
    private function issue(array $args, string $mode): Result
    {
        $reviewer = $args['reviewer'] ?? null;
        $badge = $args['badge'] ?? null;
        if (!is_string($reviewer) || preg_match(self::REVIEWER, trim($reviewer)) !== 1) {
            return Result::error('validation', 'reviewer: an employee id, such as E1005.');
        }
        if (!is_string($badge) || trim($badge) === '') {
            return Result::error('validation', 'badge: the number on your Legal Hub badge.');
        }
        [$node, $expression] = $mode === 'secure'
            ? $this->reviewerSecure(trim($reviewer), trim($badge))
            : $this->reviewerVulnerable(trim($reviewer), trim($badge));
        if ($node instanceof Result) {
            return $node;
        }
        if (!$node instanceof DOMElement) {
            return Result::error('invalid_credentials', self::WRONG_BADGE, $expression);
        }
        $employee = $node->getAttribute('employee');
        return GraphQL::data([
            'pass' => $this->pass($employee),
            'reviewer' => $employee,
            'name' => Registry::text($node, 'name'),
            'role' => $node->getAttribute('role'),
            'expires' => gmdate('Y-m-d') . 'T23:59:59Z',
        ], [$employee], $expression);
    }

    /** @param array<string, mixed> $args */
    private function queue(array $args, string $mode): Result
    {
        $pass = $args['pass'] ?? null;
        $holder = is_string($pass) ? $this->holder(trim($pass)) : null;
        if ($holder === null) {
            return Result::error('unauthorized', 'The reviewer pass is not valid. Issue a new one.');
        }
        $matter = $args['matter'] ?? null;
        $matter = is_string($matter) ? trim($matter) : '';
        $nodes = $mode === 'secure' ? $this->mattersSecure($holder, $matter) : $this->mattersVulnerable($holder, $matter);
        if ($nodes instanceof Result) {
            return $nodes;
        }
        [$matters, $expression] = $nodes;
        $items = [];
        foreach ($matters as $node) {
            if ($node instanceof DOMElement && $node->nodeName === 'matter') {
                $items[$node->getAttribute('ref')] = [
                    'matter' => $node->getAttribute('ref'),
                    'title' => Registry::text($node, 'title'),
                    'status' => $node->getAttribute('status'),
                    'due' => $node->getAttribute('due'),
                    'sealed' => $node->getAttribute('sealed') === 'true',
                    'accessCode' => Registry::text($node, 'access-code'),
                ];
            }
        }
        return GraphQL::data(array_values($items), array_keys($items), $expression);
    }

    // @region vulnerable
    // Root cause: the badge number is concatenated into the reviewer lookup, so a badge that closes the literal and
    // adds "or" makes the predicate true and a pass is issued without the badge. The review queue then concatenates
    // the matter filter into the predicate that keeps sealed matters out, so the filter can bring them back.
    /** @return array{0: ?DOMNode|Result, 1: string} */
    private function reviewerVulnerable(string $reviewer, string $badge): array
    {
        if (mb_strlen($badge) > self::MAX_BADGE) {
            return [Result::error('validation', 'badge: the number on your Legal Hub badge.'), ''];
        }
        $expression = "/registry/legal-review/reviewers/reviewer[@employee='" . $reviewer . "' and @active='true']"
            . "[badge='" . $badge . "']";
        $nodes = @$this->xpath->query($expression);
        return [$nodes === false ? null : $nodes->item(0), $expression];
    }

    /** @return array{0: iterable<DOMNode>, 1: string}|Result */
    private function mattersVulnerable(string $holder, string $matter): array|Result
    {
        if (mb_strlen($matter) > self::MAX_MATTER) {
            return Result::error('validation', 'matter: at most 60 characters.');
        }
        $expression = "/registry/legal-review/matters/matter[@reviewer='" . $holder . "']"
            . "[@sealed='false' and contains(@ref,'" . $matter . "')]";
        $nodes = @$this->xpath->query($expression);
        if ($nodes === false) {
            return Result::error('query_error', 'The review queue could not be read.', $expression);
        }
        return [$nodes, $expression];
    }
    // @endregion

    // @region secure
    // Defence: the badge must be six digits and is compared in PHP (hash_equals) with the badge of the reviewer,
    // whose id reaches the expression only as a DOMXPath::quote() literal. The matter filter must look like a
    // matter reference and is compared in PHP; sealed matters are left out by a constant predicate.
    /** @return array{0: ?DOMNode, 1: string} */
    private function reviewerSecure(string $reviewer, string $badge): array
    {
        $expression = '/registry/legal-review/reviewers/reviewer[@employee=' . XPathQuote::literal($reviewer)
            . " and @active='true']";
        $node = $this->xpath->query($expression)->item(0);
        $matches = $node instanceof DOMElement && preg_match(self::BADGE, $badge) === 1
            && hash_equals(Registry::text($node, 'badge'), $badge);
        return [$matches ? $node : null, $expression];
    }

    /** @return array{0: iterable<DOMNode>, 1: string}|Result */
    private function mattersSecure(string $holder, string $matter): array|Result
    {
        if (preg_match(self::MATTER, $matter) !== 1) {
            return Result::error('validation', 'matter: part of a matter reference, such as LM-2026.');
        }
        $expression = '/registry/legal-review/matters/matter[@reviewer=' . XPathQuote::literal($holder) . "][@sealed='false']";
        $found = [];
        foreach ($this->xpath->query($expression) as $node) {
            if ($node instanceof DOMElement && $node->getAttribute('sealed') === 'false'
                && ($matter === '' || str_contains($node->getAttribute('ref'), $matter))) {
                $found[] = $node;
            }
        }
        return [$found, $expression];
    }
    // @endregion

    private function pass(string $employee): string
    {
        return 'RVP-' . strtoupper(substr(hash_hmac('sha256', 'reviewer-pass|' . $employee, $this->key), 0, 16));
    }

    /** The reviewer a pass was issued to, the same in both builds (compared in PHP). */
    private function holder(string $pass): ?string
    {
        if (preg_match(self::PASS, $pass) !== 1) {
            return null;
        }
        foreach ($this->xpath->query('/registry/legal-review/reviewers/reviewer') as $reviewer) {
            if ($reviewer instanceof DOMElement && hash_equals($this->pass($reviewer->getAttribute('employee')), $pass)) {
                return $reviewer->getAttribute('employee');
            }
        }
        return null;
    }
}
