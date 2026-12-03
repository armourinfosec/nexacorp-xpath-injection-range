<?php

declare(strict_types=1);

namespace NexaCorp\Intranet\Labs;

use DOMDocument;
use DOMElement;
use DOMXPath;
use NexaCorp\Intranet\ArchiveMessage;
use NexaCorp\Intranet\Registry;
use NexaCorp\Intranet\Result;
use NexaCorp\Intranet\Soap;
use NexaCorp\Intranet\Store;
use NexaCorp\Intranet\XPathQuote;

/**
 * Record alerts and legal hold lifts (Records Centre):
 *
 *   alerts.keyword            the portal's /settings/alerts page: the signed-in employee's alert keyword
 *   alerts.save               the same page: saves it (one keyword per employee, kept in the lab's records)
 *   soap.archive_my_alerts    RecordsArchive GetMyAlerts: the caller's keyword and how many hold notices match it
 *   soap.archive_lift_hold    RecordsArchive LiftHold(hold, overrideCode): lifts a hold whose lift is approved
 *
 * The release reference is issued by the lift itself: it is taken out of the document before any query runs.
 */
final class RecordAlerts implements Lab, Stateful
{
    public const ID = 'soap-ins-records-alerts';
    public const DATASET = 'registry.xml';
    public const OPS = ['alerts.keyword', 'alerts.save', 'soap.archive_my_alerts', 'soap.archive_lift_hold'];
    public const SEED = ['override_code', 'release_reference'];

    public const SEEDED_HOLD = 'LH-2025-02';
    public const MAX_KEYWORD = 60;
    private const KEYWORD = '/^[A-Za-z0-9 .\/_-]{1,60}$/';
    private const HOLD = '/^LH-\d{4}-\d{2}$/';

    private DOMXPath $xpath;
    private ?Store $store = null;
    /** @var array<string, string> hold reference => release reference */
    private array $references = [];

    public function __construct(private readonly DOMDocument $document)
    {
        $this->xpath = new DOMXPath($document);
        foreach (iterator_to_array($document->getElementsByTagName('lift'), false) as $lift) {
            if ($lift instanceof DOMElement && $lift->parentNode instanceof DOMElement) {
                $this->references[$lift->parentNode->getAttribute('ref')] = $lift->getAttribute('reference');
                $lift->removeAttribute('reference');
            }
        }
    }

    public static function applySeed(DOMDocument $document, array $seed): void
    {
        foreach ($document->getElementsByTagName('hold') as $hold) {
            if ($hold instanceof DOMElement && $hold->getAttribute('ref') === self::SEEDED_HOLD) {
                $lift = Registry::child($hold, 'lift');
                $lift?->setAttribute('override', $seed['override_code'] ?? '');
                $lift?->setAttribute('reference', $seed['release_reference'] ?? '');
            }
        }
    }

    public function useStore(Store $store): void
    {
        $this->store = $store;
    }

    public function run(string $op, array $params, string $mode): Result
    {
        $actor = $params['actor'] ?? '';
        return match ($op) {
            'alerts.keyword' => $actor === '' ? self::unauthorized() : Result::ok(['alert' => $this->alert($actor)], [], null),
            'alerts.save' => $this->save($actor, $params['keyword'] ?? '', $mode),
            'soap.archive_my_alerts' => $this->myAlerts($params, $actor, $mode),
            'soap.archive_lift_hold' => $this->lift($params),
            default => Result::error('not_found', 'Unknown operation.'),
        };
    }

    private function save(string $actor, string $keyword, string $mode): Result
    {
        if ($actor === '') {
            return self::unauthorized();
        }
        $keyword = trim($keyword);
        $problem = $mode === 'secure' ? self::checkSecure($keyword) : self::checkVulnerable($keyword);
        if ($problem !== null) {
            return Result::error('validation', $problem);
        }
        $saved = $this->store()->isoTime();
        $this->store()->updateLabRecords(self::ID, static function (?DOMDocument $records) use ($actor, $keyword, $saved): array {
            if ($records === null) {
                $records = new DOMDocument('1.0', 'UTF-8');
                $records->appendChild($records->createElement('alerts'));
            }
            $root = $records->documentElement;
            foreach (iterator_to_array($root->childNodes, false) as $existing) {
                if ($existing instanceof DOMElement && $existing->getAttribute('employee') === $actor) {
                    $root->removeChild($existing);
                }
            }
            $alert = $root->appendChild($records->createElement('alert'));
            $alert->setAttribute('employee', $actor);
            $alert->setAttribute('saved', $saved);
            $alert->appendChild($records->createElement('keyword'))->appendChild($records->createTextNode($keyword));
            return [$records, null];
        });
        return Result::ok(['alert' => $this->alert($actor)], [], null);
    }

    private function myAlerts(array $params, string $actor, string $mode): Result
    {
        $request = ArchiveMessage::read($params, 'GetMyAlerts');
        if ($request instanceof Result) {
            return $request;
        }
        if ($actor === '') {
            return Soap::fault($request->version, 'Client', 'Authentication required: send an API token.', null,
                'unauthorized');
        }
        $alert = $this->alert($actor);
        if ($alert === null) {
            return $request->respond(ArchiveMessage::PREFIX, static function (DOMElement $response): void {
                Soap::add($response, 'alerts');
            }, [], null);
        }
        [$matches, $expression] = $mode === 'secure'
            ? $this->matchesSecure($alert['keyword'])
            : $this->matchesVulnerable($alert['keyword']);
        $fill = static function (DOMElement $response) use ($alert, $matches): void {
            $item = Soap::add(Soap::add($response, 'alerts'), 'alert');
            Soap::add($item, 'keyword', $alert['keyword']);
            Soap::add($item, 'notices', (string) $matches);
            Soap::add($item, 'saved', $alert['saved']);
        };
        return $request->respond(ArchiveMessage::PREFIX, $fill, [], $expression);
    }

    // @region vulnerable
    // Root cause: the page only checks a keyword's length when it is saved, and the keyword is stored as typed.
    // GetMyAlerts later pastes it into contains(subject,'…'): a quote in the stored keyword ends the literal and
    // the rest becomes part of the predicate. The reply is only a count of matching notices (an evaluation error
    // counts as none), so the stored keyword works as a yes/no question about any node in the document.
    private static function checkVulnerable(string $keyword): ?string
    {
        if ($keyword === '' || mb_strlen($keyword) > self::MAX_KEYWORD
            || preg_match('/[\x00-\x1F\x7F]/', $keyword) === 1) {
            return 'Enter a keyword of 1 to 60 characters.';
        }
        return null;
    }

    /** @return array{0: int, 1: string} */
    private function matchesVulnerable(string $keyword): array
    {
        $expression = "/registry/records-archive/notices/notice[contains(subject,'" . $keyword . "')]";
        $nodes = @$this->xpath->query($expression);
        return [$nodes === false ? 0 : self::notices($nodes), $expression];
    }
    // @endregion

    // @region secure
    // Defence: the keyword is validated when it is saved (letters, digits, spaces and . / _ -), and when it is read
    // back it enters the expression only as a DOMXPath::quote() literal, so keywords stored earlier stay text too.
    private static function checkSecure(string $keyword): ?string
    {
        if (preg_match(self::KEYWORD, $keyword) !== 1) {
            return 'Use 1 to 60 letters, digits, spaces, dots, slashes, dashes or underscores.';
        }
        return null;
    }

    /** @return array{0: int, 1: string} */
    private function matchesSecure(string $keyword): array
    {
        $expression = '/registry/records-archive/notices/notice[contains(subject,' . XPathQuote::literal($keyword) . ')]';
        return [self::notices($this->xpath->query($expression)), $expression];
    }
    // @endregion

    /** @param iterable<\DOMNode> $nodes */
    private static function notices(iterable $nodes): int
    {
        $count = 0;
        foreach ($nodes as $node) {
            if ($node instanceof DOMElement && $node->nodeName === 'notice') {
                $count++;
            }
        }
        return $count;
    }

    /** LiftHold, the same in both builds: the override code is compared in code. */
    private function lift(array $params): Result
    {
        $request = ArchiveMessage::read($params, 'LiftHold');
        if ($request instanceof Result) {
            return $request;
        }
        $ref = ArchiveMessage::value($request, 'hold', 32);
        if ($ref instanceof Result) {
            return $ref;
        }
        $code = ArchiveMessage::value($request, 'overrideCode', 32);
        if ($code instanceof Result) {
            return $code;
        }
        $ref = trim($ref);
        if (preg_match(self::HOLD, $ref) !== 1) {
            return Soap::fault($request->version, 'Client', 'hold is a legal hold reference such as LH-2026-03.', null,
                'validation');
        }
        $hold = null;
        foreach ($this->document->getElementsByTagName('hold') as $candidate) {
            if ($candidate instanceof DOMElement && $candidate->getAttribute('ref') === $ref) {
                $hold = $candidate;
            }
        }
        if ($hold === null) {
            return Soap::fault($request->version, 'Client', "There is no legal hold $ref.", null, 'not_found');
        }
        $lift = Registry::child($hold, 'lift');
        if ($lift === null) {
            return Soap::fault($request->version, 'Client', "Hold $ref has no approved lift.", null, 'validation');
        }
        $expected = $lift->getAttribute('override');
        if ($expected === '' || !hash_equals($expected, trim($code))) {
            return Soap::fault($request->version, 'Client', 'The override code is not correct for this hold.', null,
                'invalid_code');
        }
        $reference = $this->references[$ref] ?? '';
        $fill = static function (DOMElement $response) use ($ref, $hold, $lift, $reference): void {
            Soap::add($response, 'hold', null, ['ref' => $ref, 'matter' => $hold->getAttribute('matter')]);
            Soap::add($response, 'status', 'lifted');
            Soap::add($response, 'approvedBy', $lift->getAttribute('approved-by'));
            Soap::add($response, 'releaseReference', $reference);
        };
        return $request->respond(ArchiveMessage::PREFIX, $fill, [$ref], null);
    }

    /** @return array{keyword: string, saved: string}|null */
    private function alert(string $actor): ?array
    {
        $records = $this->store()->labRecords(self::ID);
        if ($records === null) {
            return null;
        }
        foreach ($records->getElementsByTagName('alert') as $alert) {
            if ($alert instanceof DOMElement && $alert->getAttribute('employee') === $actor) {
                return ['keyword' => Registry::text($alert, 'keyword'), 'saved' => $alert->getAttribute('saved')];
            }
        }
        return null;
    }

    private function store(): Store
    {
        return $this->store ?? throw new \LogicException('RecordAlerts needs the store (Stateful).');
    }

    private static function unauthorized(): Result
    {
        return Result::error('unauthorized', 'Sign in to manage record alerts.');
    }
}
