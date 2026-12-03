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
 * Document revision histories kept by records management (Workplace GraphQL):
 *
 *   gql.document_revisions   Document.revisions(asOfficer): a document's revisions, oldest first. Records officers
 *                            pass their staff number to see withdrawn and redacted revisions too.
 *   gql.revision_open        Query.revision(id, delegation): a withdrawn or redacted revision, for the delegation
 *                            code of the officer who withdrew or redacted it
 *
 * Officers' delegation codes and the redaction key are written on every reset (none is in the dataset file).
 */
final class RevisionHistory implements Lab
{
    public const ID = 'graphql-ins-revision-officer';
    public const DATASET = 'registry.xml';
    public const OPS = ['gql.document_revisions', 'gql.revision_open'];
    public const SEED = ['delegation_code', 'redaction_key'];

    public const SEEDED_DOCUMENT = 'DOC-2024-0040';
    public const RECORDS_MANAGER = '1015';
    public const MAX_OFFICER = 60;
    private const DOCUMENT = '/^DOC-\d{4}-\d{4}$/';
    private const REVISION = '/^(DOC-\d{4}-\d{4})-R(\d{1,2})$/';
    private const OFFICER = '/^E?(\d{4})$/';
    private const HISTORY = '/registry/records-management/history';
    private const BAD_OFFICER = 'asOfficer: a staff number (an employee id without the E).';

    private DOMXPath $xpath;

    public function __construct(DOMDocument $document)
    {
        $this->xpath = new DOMXPath($document);
    }

    public static function applySeed(DOMDocument $document, array $seed): void
    {
        $delegation = $seed['delegation_code'] ?? '';
        foreach ($document->getElementsByTagName('officer') as $officer) {
            if ($officer instanceof DOMElement && $delegation !== '') {
                $number = $officer->getAttribute('number');
                $officer->setAttribute('delegation', $number === self::RECORDS_MANAGER
                    ? $delegation : 'DLG-' . substr((string) hexdec(substr(hash('sha256', $delegation . '|' . $number), 0, 12)) . '00000000', 0, 8));
            }
        }
        foreach ($document->getElementsByTagName('history') as $history) {
            if ($history instanceof DOMElement && $history->getAttribute('doc') === self::SEEDED_DOCUMENT) {
                foreach (Registry::children($history, 'revision') as $revision) {
                    if ($revision->hasAttribute('redaction-key')) {
                        $revision->setAttribute('redaction-key', $seed['redaction_key'] ?? '');
                    }
                }
            }
        }
    }

    public function run(string $op, array $params, string $mode): Result
    {
        $clearance = Registry::clearance($params['clearance'] ?? null);
        $args = GraphQL::args($params);
        if ($op === 'gql.revision_open') {
            return $this->open($args, $clearance);
        }
        $doc = GraphQL::parent($params)['id'] ?? null;
        if (!is_string($doc) || preg_match(self::DOCUMENT, $doc) !== 1 || !$this->cleared($doc, $clearance)) {
            return GraphQL::data([]);
        }
        $officer = $args['asOfficer'] ?? null;
        if (is_int($officer)) {
            $officer = (string) $officer;
        }
        $officer = is_string($officer) ? trim($officer) : '';
        $found = $mode === 'secure'
            ? $this->revisionsSecure($doc, $officer, (string) ($params['employee'] ?? ''))
            : $this->revisionsVulnerable($doc, $officer);
        if ($found instanceof Result) {
            return $found;
        }
        [$nodes, $expression] = $found;
        $rows = [];
        foreach ($nodes as $node) {
            if ($node instanceof DOMElement && $node->nodeName === 'revision') {
                $rows[$node->getAttribute('number')] = self::row($doc, $node);
            }
        }
        ksort($rows, SORT_NUMERIC);
        return GraphQL::data(array_values($rows), [$doc], $expression);
    }

    // @region vulnerable
    // Root cause: the staff number is pasted into the predicate unquoted (staff numbers are numbers), so anything
    // after it is evaluated as part of the condition on the officer. Quotes are refused, but XPath 1.0 needs none to
    // read a value: the officer element's own attributes, substring() and numeric comparisons are enough. The
    // condition decides whether officers-only revisions are listed, so the list's length answers yes or no; an
    // evaluation error falls back to the published revisions.
    /** @return array{0: iterable<DOMNode>, 1: string}|Result */
    private function revisionsVulnerable(string $doc, string $officer): array|Result
    {
        $base = self::HISTORY . "[@doc='" . $doc . "']/revision";
        if ($officer === '') {
            $expression = $base . "[@access='all']";
            return [$this->xpath->query($expression), $expression];
        }
        if (mb_strlen($officer) > self::MAX_OFFICER || strpbrk($officer, "'\"") !== false) {
            return Result::error('validation', self::BAD_OFFICER);
        }
        $number = ($officer[0] === 'E' || $officer[0] === 'e') ? substr($officer, 1) : $officer;
        $expression = $base . "[@access='all' or /registry/records-management/officers/officer[@number=" . $number
            . "][@active='true']]";
        $nodes = @$this->xpath->query($expression);
        if ($nodes === false) {
            $expression = $base . "[@access='all']";
            $nodes = $this->xpath->query($expression);
        }
        return [$nodes, $expression];
    }
    // @endregion

    // @region secure
    // Defence: the staff number must be four digits (optionally after E) and is honoured only when it is the
    // caller's own and belongs to an active records officer, both compared in PHP. The document id reaches the
    // expression only as a DOMXPath::quote() literal, and the revisions are filtered in PHP.
    /** @return array{0: iterable<DOMNode>, 1: string}|Result */
    private function revisionsSecure(string $doc, string $officer, string $employee): array|Result
    {
        $officerView = false;
        if ($officer !== '') {
            if (preg_match(self::OFFICER, $officer, $match) !== 1) {
                return Result::error('validation', self::BAD_OFFICER);
            }
            if ($employee === 'E' . $match[1]) {
                foreach ($this->xpath->query('/registry/records-management/officers/officer') as $node) {
                    $officerView = $officerView || ($node instanceof DOMElement && $node->getAttribute('number') === $match[1]
                        && $node->getAttribute('active') === 'true');
                }
            }
        }
        $expression = self::HISTORY . '[@doc=' . XPathQuote::literal($doc) . ']/revision';
        $found = [];
        foreach ($this->xpath->query($expression) as $node) {
            if ($node instanceof DOMElement && ($officerView || $node->getAttribute('access') === 'all')) {
                $found[] = $node;
            }
        }
        return [$found, $expression];
    }
    // @endregion

    /**
     * Query.revision(id, delegation), the same in both builds: the revision is found and the delegation code
     * compared in PHP. Limited to 10 attempts per 5 minutes (Server::RATE_LIMITED).
     *
     * @param array<string, mixed> $args
     */
    private function open(array $args, string $clearance): Result
    {
        $id = $args['id'] ?? null;
        $delegation = $args['delegation'] ?? null;
        if (!is_string($id) || preg_match(self::REVISION, trim($id), $match) !== 1) {
            return Result::error('validation', 'id: a revision id, such as DOC-2024-0040-R2.');
        }
        $id = trim($id);
        $revision = null;
        foreach ($this->xpath->query(self::HISTORY) as $history) {
            if ($history instanceof DOMElement && $history->getAttribute('doc') === $match[1]) {
                foreach (Registry::children($history, 'revision') as $candidate) {
                    if ($candidate->getAttribute('number') === (string) (int) $match[2]) {
                        $revision = $candidate;
                    }
                }
            }
        }
        if ($revision === null || !$this->cleared($match[1], $clearance)) {
            return Result::error('not_found', "There is no revision $id.");
        }
        if ($revision->getAttribute('access') === 'all') {
            return Result::error('validation', "Revision $id is published: read it in the revision history.");
        }
        $expected = '';
        foreach ($this->xpath->query('/registry/records-management/officers/officer') as $officer) {
            if ($officer instanceof DOMElement && $officer->getAttribute('number') === $revision->getAttribute('officer')) {
                $expected = $officer->getAttribute('delegation');
            }
        }
        if ($expected === '' || !is_string($delegation) || !hash_equals($expected, trim($delegation))) {
            return Result::error('invalid_code',
                'The delegation code is not correct for the officer who withdrew or redacted this revision.');
        }
        $key = $revision->getAttribute('redaction-key');
        return GraphQL::data(self::row($match[1], $revision) + ['redactionKey' => $key === '' ? null : $key], [$id]);
    }

    /** Whether the caller may read the document (the registry's own clearance rule). */
    private function cleared(string $doc, string $clearance): bool
    {
        $document = Registry::byId($this->xpath->query('/registry/document'), $doc);
        return $document !== null && Registry::cleared($document, $clearance);
    }

    /** @return array<string, mixed> */
    private static function row(string $doc, DOMElement $revision): array
    {
        return [
            'id' => $doc . '-R' . $revision->getAttribute('number'),
            'number' => (int) $revision->getAttribute('number'),
            'date' => $revision->getAttribute('date'),
            'state' => $revision->getAttribute('state'),
            'editedBy' => $revision->getAttribute('by'),
            'note' => Registry::text($revision, 'note'),
        ];
    }
}
