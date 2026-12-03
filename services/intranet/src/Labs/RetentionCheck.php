<?php

declare(strict_types=1);

namespace NexaCorp\Intranet\Labs;

use DOMDocument;
use DOMElement;
use DOMNode;
use DOMXPath;
use NexaCorp\Intranet\ArchiveMessage;
use NexaCorp\Intranet\Registry;
use NexaCorp\Intranet\Result;
use NexaCorp\Intranet\Soap;
use NexaCorp\Intranet\XPathQuote;

/**
 * RecordsArchive SOAP service (Records Centre), retention checks and deposit releases:
 *
 *   soap.archive_check_retention  CheckRetention(reference)       <retained>true|false</retained>
 *   soap.archive_release          ReleaseArchive(archive, passphrase)   releases a deposit awaiting release
 *
 * Retention checks are called by the scanning stations, so their messages pass the retention screen first: no
 * quotes, character references or CDATA sections in the text, and none of the words or, and, contains.
 */
final class RetentionCheck implements Lab
{
    public const ID = 'soap-vh-retention-encoding';
    public const DATASET = 'registry.xml';
    public const OPS = ['soap.archive_check_retention', 'soap.archive_release'];
    public const SEED = ['passphrase'];

    public const SEEDED_DEPOSIT = 'ARC-2026-0118';
    public const MAX_REFERENCE = 48;
    private const REFERENCE = '/^RC-\d{4}-\d{4}$/';
    private const DEPOSIT = '/^ARC-\d{4}-\d{4}$/';

    private DOMXPath $xpath;

    public function __construct(private readonly DOMDocument $document)
    {
        $this->xpath = new DOMXPath($document);
    }

    public static function applySeed(DOMDocument $document, array $seed): void
    {
        foreach ($document->getElementsByTagName('deposit') as $deposit) {
            if ($deposit instanceof DOMElement && $deposit->getAttribute('id') === self::SEEDED_DEPOSIT) {
                $passphrase = Registry::child($deposit, 'passphrase');
                if ($passphrase !== null) {
                    $passphrase->textContent = $seed['passphrase'] ?? '';
                }
            }
        }
    }

    public function run(string $op, array $params, string $mode): Result
    {
        return match ($op) {
            'soap.archive_check_retention' => $this->check($params, $mode),
            'soap.archive_release' => $this->release($params),
            default => Result::error('not_found', 'Unknown operation.'),
        };
    }

    /** Both builds: the retention screen on the raw message, the envelope, then the decoded reference. */
    private function check(array $params, string $mode): Result
    {
        if (self::screened($params['envelope'] ?? '')) {
            return Soap::fault(Soap::version($params), 'Client', 'The request contains characters that are not allowed.',
                null, 'validation');
        }
        $request = ArchiveMessage::read($params, 'CheckRetention');
        if ($request instanceof Result) {
            return $request;
        }
        $reference = ArchiveMessage::value($request, 'reference', self::MAX_REFERENCE);
        if ($reference instanceof Result) {
            return $reference;
        }
        return $mode === 'secure'
            ? $this->checkSecure($request, trim($reference))
            : $this->checkVulnerable($request, trim($reference));
    }

    /**
     * The retention screen: the message may not hold a CDATA section, and the text between its tags may not hold
     * quotes, character references or the words or, and, contains.
     */
    private static function screened(string $envelope): bool
    {
        if (stripos($envelope, '<![CDATA[') !== false) {
            return true;
        }
        preg_match_all('/>([^<]*)</', $envelope, $texts);
        foreach ($texts[1] as $text) {
            if (preg_match('/[\'"]|&#|&apos;|&quot;|\b(?:or|and|contains)\b/i', $text) === 1) {
                return true;
            }
        }
        return false;
    }

    // @region vulnerable
    // Root cause: the screen reads the raw message, but the reference is decoded afterwards: an accessor typed
    // xsi:type="xsd:base64Binary" (SOAP encoding) carries any text past it. The decoded reference is only
    // length-checked, then concatenated into the string literal, so a quote in it ends the literal and the rest
    // becomes part of the predicate. The answer is only true or false, which is enough to test any condition.
    private function checkVulnerable(Soap $request, string $reference): Result
    {
        $expression = "/registry/records-archive/retention/record[@reference='" . $reference
            . "' and @status='retained']";
        $nodes = @$this->xpath->query($expression);
        if ($nodes === false) {
            return Soap::fault($request->version, 'Server', 'The retention check could not be completed.', $expression,
                'query_error');
        }
        return self::retained($request, iterator_to_array($nodes, false), $expression);
    }
    // @endregion

    // @region secure
    // Defence: the decoded reference must be a retention reference (RC-yyyy-nnnn) whatever its encoding, it enters
    // the expression only as a DOMXPath::quote() literal, and only retained records count in code too.
    private function checkSecure(Soap $request, string $reference): Result
    {
        if (preg_match(self::REFERENCE, $reference) !== 1) {
            return Soap::fault($request->version, 'Client', 'reference is a retention reference such as RC-2022-0063.',
                null, 'validation');
        }
        $expression = '/registry/records-archive/retention/record[@reference=' . XPathQuote::literal($reference)
            . " and @status='retained']";
        $records = array_filter(iterator_to_array($this->xpath->query($expression), false),
            static fn (DOMNode $n): bool => $n instanceof DOMElement && $n->getAttribute('status') === 'retained');
        return self::retained($request, array_values($records), $expression);
    }
    // @endregion

    /** @param list<DOMNode> $nodes */
    private static function retained(Soap $request, array $nodes, string $expression): Result
    {
        $refs = [];
        foreach ($nodes as $node) {
            if ($node instanceof DOMElement && $node->nodeName === 'record') {
                $refs[] = $node->getAttribute('reference');
            }
        }
        $fill = static function (DOMElement $response) use ($refs): void {
            Soap::add($response, 'retained', $refs === [] ? 'false' : 'true');
        };
        return $request->respond(ArchiveMessage::PREFIX, $fill, $refs, $expression);
    }

    /** ReleaseArchive, the same in both builds: the deposit's passphrase is compared in code. */
    private function release(array $params): Result
    {
        $request = ArchiveMessage::read($params, 'ReleaseArchive');
        if ($request instanceof Result) {
            return $request;
        }
        $archive = ArchiveMessage::value($request, 'archive', 32);
        if ($archive instanceof Result) {
            return $archive;
        }
        $passphrase = ArchiveMessage::value($request, 'passphrase', 64);
        if ($passphrase instanceof Result) {
            return $passphrase;
        }
        $archive = trim($archive);
        if (preg_match(self::DEPOSIT, $archive) !== 1) {
            return Soap::fault($request->version, 'Client', 'archive is a deposit number such as ARC-2026-0124.', null,
                'validation');
        }
        $deposit = null;
        foreach ($this->document->getElementsByTagName('deposit') as $candidate) {
            if ($candidate instanceof DOMElement && $candidate->getAttribute('id') === $archive) {
                $deposit = $candidate;
            }
        }
        if ($deposit === null) {
            return Soap::fault($request->version, 'Client', "There is no deposit $archive.", null, 'not_found');
        }
        if ($deposit->getAttribute('status') !== 'awaiting-release') {
            return Soap::fault($request->version, 'Client', "Deposit $archive is not awaiting release.", null,
                'validation');
        }
        $expected = Registry::text($deposit, 'passphrase');
        if ($expected === '' || !hash_equals($expected, trim($passphrase))) {
            return Soap::fault($request->version, 'Client', 'The passphrase is not correct for this deposit.', null,
                'invalid_code');
        }
        $fill = static function (DOMElement $response) use ($deposit): void {
            Soap::add($response, 'released', 'true');
            Soap::add($response, 'deposit', null, ['id' => $deposit->getAttribute('id'),
                'series' => $deposit->getAttribute('series'), 'boxes' => $deposit->getAttribute('boxes')]);
            Soap::add($response, 'collection',
                'The boxes are ready for collection at the Records Centre desk from the next working day.');
        };
        return $request->respond(ArchiveMessage::PREFIX, $fill, [$archive], null,
            ['type' => 'archive.unlocked', 'object' => $archive]);
    }
}
