<?php

declare(strict_types=1);

namespace NexaCorp\Intranet\Labs;

use DOMAttr;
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
 * RecordsArchive SOAP service (Records Centre), boxes:
 *
 *   soap.archive_sealed_index  GetSealedIndex(hold)   the sealed boxes listed under a legal hold
 *   soap.archive_box_manifest  GetBoxManifest(box)    the documents in an open box
 *
 * Boxes under a legal hold are sealed: their manifests are withheld, and counsel may withhold a box from the
 * sealed index as well. Each sealed box carries its seal (date, officer and seal code).
 */
final class SealedBoxes implements Lab
{
    public const ID = 'soap-ins-sealed-records-index';
    public const DATASET = 'registry.xml';
    public const OPS = ['soap.archive_sealed_index', 'soap.archive_box_manifest'];
    public const SEED = ['seal_code'];

    public const SEEDED_BOX = 'BOX-8814';
    private const HOLD = '/^LH-\d{4}-\d{2}$/';
    private const MAX_HOLD = 32;
    private const MAX_BOX = 40;

    private DOMXPath $xpath;

    public function __construct(private readonly DOMDocument $document)
    {
        $this->xpath = new DOMXPath($document);
    }

    public static function applySeed(DOMDocument $document, array $seed): void
    {
        foreach ($document->getElementsByTagName('box') as $box) {
            if ($box instanceof DOMElement && $box->getAttribute('id') === self::SEEDED_BOX) {
                Registry::child($box, 'seal')?->setAttribute('code', $seed['seal_code'] ?? '');
            }
        }
    }

    public function run(string $op, array $params, string $mode): Result
    {
        return match ($op) {
            'soap.archive_sealed_index' => $this->index($params, $mode),
            'soap.archive_box_manifest' => $this->manifest($params, $mode),
            default => Result::error('not_found', 'Unknown operation.'),
        };
    }

    private function index(array $params, string $mode): Result
    {
        $request = ArchiveMessage::read($params, 'GetSealedIndex');
        if ($request instanceof Result) {
            return $request;
        }
        $hold = ArchiveMessage::value($request, 'hold', self::MAX_HOLD);
        if ($hold instanceof Result) {
            return $hold;
        }
        $hold = trim($hold);
        return $mode === 'secure' ? $this->indexSecure($request, $hold) : $this->indexVulnerable($request, $hold);
    }

    private function manifest(array $params, string $mode): Result
    {
        $request = ArchiveMessage::read($params, 'GetBoxManifest');
        if ($request instanceof Result) {
            return $request;
        }
        $box = ArchiveMessage::value($request, 'box', self::MAX_BOX);
        if ($box instanceof Result) {
            return $box;
        }
        $box = trim($box);
        if (preg_match('/^\d{1,6}/', $box, $number) !== 1) {
            return self::notANumber($request);
        }
        $target = null;
        foreach ($this->document->getElementsByTagName('box') as $candidate) {
            if ($candidate instanceof DOMElement && $candidate->getAttribute('number') === $number[0]) {
                $target = $candidate;
            }
        }
        if ($target === null) {
            return Soap::fault($request->version, 'Client', "There is no box {$number[0]} at the Records Centre.", null,
                'not_found');
        }
        return $mode === 'secure'
            ? $this->manifestSecure($request, $target, $box)
            : $this->manifestVulnerable($request, $target, $box);
    }

    // @region vulnerable
    // Root cause (index): the hold reference is concatenated into a string literal and only its length is checked,
    // so a quote ends the literal, and a union adds boxes the index leaves out (those withheld from it).
    // Root cause (manifest): the box number is pasted in without quotes, as a number, behind a check for quote
    // characters only. Without a literal, ] still closes the predicate and the value can continue the path (to
    // the box's seal and its attributes) and use | to set the rest of the expression aside.
    private function indexVulnerable(Soap $request, string $hold): Result
    {
        if ($hold === '') {
            return self::notAHold($request);
        }
        $expression = "/registry/records-archive/hold[@ref='" . $hold . "']/box[@listed='true']";
        $nodes = @$this->xpath->query($expression);
        if ($nodes === false) {
            return Soap::fault($request->version, 'Server', 'The index could not be read.', $expression, 'query_error');
        }
        return self::listing($request, $hold, iterator_to_array($nodes, false), $expression);
    }

    private function manifestVulnerable(Soap $request, DOMElement $target, string $box): Result
    {
        if (preg_match('/[\'"]/', $box) === 1) {
            return self::notANumber($request);
        }
        $expression = '/registry/records-archive//box[@number=' . $box . " and @status='open']/manifest/item";
        $nodes = @$this->xpath->query($expression);
        if ($nodes === false) {
            return Soap::fault($request->version, 'Server', 'The manifest could not be read.', $expression,
                'query_error');
        }
        return self::items($request, $target, iterator_to_array($nodes, false), $expression);
    }
    // @endregion

    // @region secure
    // Defence: the hold must be a legal hold reference and the box a number, before anything else; the hold enters
    // the expression only as a DOMXPath::quote() literal and the box as an integer; boxes withheld from the index
    // and sealed boxes are filtered in code as well.
    private function indexSecure(Soap $request, string $hold): Result
    {
        if (preg_match(self::HOLD, $hold) !== 1) {
            return self::notAHold($request);
        }
        $expression = '/registry/records-archive/hold[@ref=' . XPathQuote::literal($hold) . "]/box[@listed='true']";
        $listed = array_filter(iterator_to_array($this->xpath->query($expression), false),
            static fn (DOMNode $n): bool => $n instanceof DOMElement && $n->getAttribute('listed') === 'true');
        return self::listing($request, $hold, array_values($listed), $expression);
    }

    private function manifestSecure(Soap $request, DOMElement $target, string $box): Result
    {
        if (preg_match('/^\d{1,6}$/', $box) !== 1) {
            return self::notANumber($request);
        }
        $expression = '/registry/records-archive//box[@number=' . (int) $box . " and @status='open']/manifest/item";
        $items = $target->getAttribute('status') === 'open' ? iterator_to_array($this->xpath->query($expression), false) : [];
        return self::items($request, $target, $items, $expression);
    }
    // @endregion

    /** @param list<DOMNode> $nodes */
    private static function listing(Soap $request, string $hold, array $nodes, string $expression): Result
    {
        $boxes = array_values(array_filter($nodes,
            static fn (DOMNode $n): bool => $n instanceof DOMElement && $n->nodeName === 'box'));
        $fill = static function (DOMElement $response) use ($hold, $boxes): void {
            Soap::add($response, 'hold', $hold);
            Soap::add($response, 'count', (string) count($boxes));
            $list = Soap::add($response, 'boxes');
            foreach ($boxes as $box) {
                $item = Soap::add($list, 'box', null, ['id' => $box->getAttribute('id'),
                    'number' => $box->getAttribute('number')]);
                Soap::add($item, 'label', Registry::text($box, 'label'));
                Soap::add($item, 'series', $box->getAttribute('series'));
                Soap::add($item, 'status', $box->getAttribute('status'));
                $seal = Registry::child($box, 'seal');
                if ($seal !== null) {
                    Soap::add($item, 'sealed', null, ['on' => $seal->getAttribute('sealed-on'),
                        'by' => $seal->getAttribute('sealed-by')]);
                }
            }
        };
        $ids = array_map(static fn (DOMElement $b): string => $b->getAttribute('id'), $boxes);
        return $request->respond(ArchiveMessage::PREFIX, $fill, $ids, $expression);
    }

    /**
     * The manifest of the requested box: only nodes inside that box are written (items with their document id,
     * anything else as its text). A sealed box with nothing to write is a fault.
     *
     * @param list<DOMNode> $nodes
     */
    private static function items(Soap $request, DOMElement $target, array $nodes, string $expression): Result
    {
        $inside = array_values(array_filter($nodes,
            static fn (DOMNode $n): bool => self::boxOf($n)?->isSameNode($target) === true));
        if ($inside === [] && $target->getAttribute('status') !== 'open') {
            return Soap::fault($request->version, 'Client', 'Box ' . $target->getAttribute('number')
                . ' is sealed under a legal hold. Its manifest is not available.', $expression, 'forbidden');
        }
        $fill = static function (DOMElement $response) use ($target, $inside): void {
            Soap::add($response, 'box', null, ['id' => $target->getAttribute('id'),
                'number' => $target->getAttribute('number')]);
            Soap::add($response, 'label', Registry::text($target, 'label'));
            $list = Soap::add($response, 'items');
            foreach ($inside as $node) {
                $text = trim((string) preg_replace('/\s+/u', ' ', $node->textContent));
                $doc = $node instanceof DOMElement && $node->nodeName === 'item' ? $node->getAttribute('doc') : null;
                Soap::add($list, 'item', $text, $doc === null ? [] : ['doc' => $doc]);
            }
        };
        return $request->respond(ArchiveMessage::PREFIX, $fill, [$target->getAttribute('id')], $expression);
    }

    /** The box element a node belongs to (itself, or its nearest box ancestor). */
    private static function boxOf(DOMNode $node): ?DOMElement
    {
        $current = $node instanceof DOMAttr ? $node->ownerElement : $node;
        while ($current instanceof DOMElement) {
            if ($current->nodeName === 'box') {
                return $current;
            }
            $current = $current->parentNode;
        }
        return null;
    }

    private static function notAHold(Soap $request): Result
    {
        return Soap::fault($request->version, 'Client', 'hold is a legal hold reference such as LH-2025-02.', null,
            'validation');
    }

    private static function notANumber(Soap $request): Result
    {
        return Soap::fault($request->version, 'Client', 'box is a box number such as 4412.', null, 'validation');
    }
}
