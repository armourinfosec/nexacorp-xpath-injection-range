<?php

declare(strict_types=1);

namespace NexaCorp\Intranet\Labs;

use DOMAttr;
use DOMDocument;
use DOMElement;
use DOMNode;
use DOMXPath;
use NexaCorp\Intranet\Registry;
use NexaCorp\Intranet\Result;
use NexaCorp\Intranet\XPathQuote;

/**
 * The records centre over REST v2: boxes of paper records held off site, by retrieval desk (site + department).
 *
 *   rest.archives_series      GET /api/v2/archives                          series with open boxes, and links
 *   rest.archives_index       GET /api/v2/archives/index?series=FIN         the boxes of a series
 *   rest.archive_box_section  GET /api/v2/archives/boxes/{box}/{section}?desk=LDN-CW-FIN   a box's label or contents
 *
 * Sealed boxes (litigation holds) are never listed; their desk is withheld and only their label may be read, by
 * the desk that holds them. Each desk keeps a seal register for its sealed boxes.
 */
final class ArchiveBoxes implements Lab
{
    public const ID = 'rest-ins-archive-hypermedia';
    public const DATASET = 'registry.xml';
    public const OPS = ['rest.archives_series', 'rest.archives_index', 'rest.archive_box_section'];
    public const SEED = ['seal_code'];

    public const SEEDED_BOX = 'BOX-7731';
    public const SECTIONS = ['label', 'contents'];
    private const DESK = '/^[A-Z]{2,6}(?:-[A-Z]{2,6}){1,2}$/';
    private const BOX = '/^BOX-\d{4}$/';
    private const SERIES = '/^[A-Z]{2,6}$/';

    private DOMXPath $xpath;

    public function __construct(private readonly DOMDocument $document)
    {
        $this->xpath = new DOMXPath($document);
    }

    public static function applySeed(DOMDocument $document, array $seed): void
    {
        $value = $seed['seal_code'] ?? '';
        foreach ($document->getElementsByTagName('seal') as $seal) {
            if ($seal instanceof DOMElement && $seal->getAttribute('box') === self::SEEDED_BOX) {
                $seal->textContent = $value;
            }
        }
    }

    public function run(string $op, array $params, string $mode): Result
    {
        return match ($op) {
            'rest.archives_series' => $this->series(),
            'rest.archives_index' => $mode === 'secure'
                ? $this->indexSecure($params['series'] ?? '') : $this->indexVulnerable($params['series'] ?? ''),
            'rest.archive_box_section' => $this->section($params, $mode),
            default => Result::error('not_found', 'Unknown operation.'),
        };
    }

    /** The series that have open boxes, read with DOM calls (no expression). */
    private function series(): Result
    {
        $series = [];
        foreach ($this->boxes() as $box) {
            if ($box->getAttribute('status') === 'open') {
                $code = $box->getAttribute('series');
                $series[$code] = ($series[$code] ?? 0) + 1;
            }
        }
        ksort($series);
        $names = ['CS' => 'Customer records', 'FIN' => 'Finance records', 'OPS' => 'Operations records',
            'PUB' => 'Published policies'];
        $items = [];
        foreach ($series as $code => $count) {
            $items[] = ['code' => $code, 'name' => $names[$code] ?? $code, 'boxes' => $count];
        }
        return Result::json(200, ['operator' => 'NexaCorp Records Centre', 'series' => $items, '_links' => [
            'self' => ['href' => '/api/v2/archives'],
            'index' => ['href' => '/api/v2/archives/index{?series}', 'templated' => true],
        ]]);
    }

    // @region vulnerable
    // Root cause (index): the series code is concatenated into a string literal. The guard only keeps path
    // characters out (/ \ . :), so a quote still ends the literal and the rest of the value becomes part of the
    // predicate on each box, which can select the sealed boxes the index never lists.
    // Root cause (section): the section is pasted in as the last location step. The guard only blocks "/", "\",
    // ".." and quotes, as for a file name, but a single step can use any axis (parent::, following-sibling::, …).
    private function indexVulnerable(string $series): Result
    {
        if ($series === '' || strlen($series) > 80 || preg_match('#[/\\\\.:]#', $series) === 1) {
            return Result::jsonError(400, 'invalid_series', 'series is a series code from GET /archives.', null,
                'validation');
        }
        $expression = "/registry/records-centre/desk/box[@status='open' and @series='" . $series . "']";
        $nodes = @$this->xpath->query($expression);
        if ($nodes === false) {
            return Result::jsonError(400, 'invalid_series', 'The index could not be read.', $expression, 'query_error');
        }
        return $this->listing($series, iterator_to_array($nodes, false), $expression);
    }

    private function sectionVulnerable(DOMElement $box, string $desk, string $section): Result
    {
        if ($section === '' || strlen($section) > 160 || preg_match('#[/\\\\\'"]|\.\.#', $section) === 1) {
            return Result::jsonError(400, 'invalid_section', 'section is label or contents.', null, 'validation');
        }
        if ($box->getAttribute('status') === 'sealed' && $section === 'contents') {
            return self::sealed();
        }
        $expression = "/registry/records-centre/desk[@code='" . $desk . "']/box[@id='" . $box->getAttribute('id')
            . "']/" . $section;
        $nodes = @$this->xpath->query($expression);
        if ($nodes === false) {
            return Result::jsonError(400, 'invalid_section', 'section is label or contents.', $expression, 'query_error');
        }
        return $this->sectionReply($box, $desk, $section, iterator_to_array($nodes, false), $expression);
    }
    // @endregion

    // @region secure
    // Defence: the series and the section come from fixed lists (the section picks one of two fixed steps), values
    // reach the expression only as DOMDocument-safe DOMXPath::quote() literals, and sealed boxes are dropped from
    // the index in code too.
    private function indexSecure(string $series): Result
    {
        if (preg_match(self::SERIES, $series) !== 1) {
            return Result::jsonError(400, 'invalid_series', 'series is a series code from GET /archives.', null,
                'validation');
        }
        $expression = "/registry/records-centre/desk/box[@status='open' and @series=" . XPathQuote::literal($series) . ']';
        $open = array_values(array_filter(iterator_to_array($this->xpath->query($expression), false),
            static fn (DOMNode $n): bool => $n instanceof DOMElement && $n->getAttribute('status') === 'open'));
        return $this->listing($series, $open, $expression);
    }

    private function sectionSecure(DOMElement $box, string $desk, string $section): Result
    {
        if (!in_array($section, self::SECTIONS, true)) {
            return Result::jsonError(400, 'invalid_section', 'section is label or contents.', null, 'validation');
        }
        if ($box->getAttribute('status') === 'sealed' && $section === 'contents') {
            return self::sealed();
        }
        $expression = '/registry/records-centre/desk[@code=' . XPathQuote::literal($desk) . ']/box[@id='
            . XPathQuote::literal($box->getAttribute('id')) . ']/' . ($section === 'label' ? 'label' : 'contents');
        return $this->sectionReply($box, $desk, $section, iterator_to_array($this->xpath->query($expression), false),
            $expression);
    }
    // @endregion

    /** Shared checks of a section request: the desk and box formats, and the box being held at that desk. */
    private function section(array $params, string $mode): Result
    {
        $desk = $params['desk'] ?? '';
        $id = $params['box'] ?? '';
        if (preg_match(self::DESK, $desk) !== 1) {
            return Result::jsonError(400, 'invalid_desk', 'desk is the retrieval desk code of the box.', null,
                'validation');
        }
        if (preg_match(self::BOX, $id) !== 1) {
            return Result::jsonError(400, 'invalid_box', 'box is a box number such as BOX-0412.', null, 'validation');
        }
        $box = null;
        foreach ($this->boxes() as $candidate) {
            $parent = $candidate->parentNode;
            if ($candidate->getAttribute('id') === $id && $parent instanceof DOMElement
                && $parent->getAttribute('code') === $desk) {
                $box = $candidate;
            }
        }
        if ($box === null) {
            return Result::jsonError(404, 'not_found', 'There is no box ' . $id . ' at desk ' . $desk . '.', null,
                'not_found');
        }
        return $mode === 'secure'
            ? $this->sectionSecure($box, $desk, $params['section'] ?? '')
            : $this->sectionVulnerable($box, $desk, $params['section'] ?? '');
    }

    /** @return list<DOMElement> */
    private function boxes(): array
    {
        $boxes = [];
        foreach ($this->document->getElementsByTagName('box') as $box) {
            if ($box instanceof DOMElement) {
                $boxes[] = $box;
            }
        }
        return $boxes;
    }

    /** @param list<DOMNode> $nodes */
    private function listing(string $series, array $nodes, string $expression): Result
    {
        $items = [];
        foreach ($nodes as $box) {
            if (!$box instanceof DOMElement || $box->nodeName !== 'box') {
                continue;
            }
            $id = $box->getAttribute('id');
            $desk = $box->parentNode instanceof DOMElement ? $box->parentNode->getAttribute('code') : '';
            $open = $box->getAttribute('status') === 'open';
            $items[] = [
                'id' => $id,
                'series' => $box->getAttribute('series'),
                'label' => Registry::text($box, 'label'),
                'status' => $box->getAttribute('status'),
                'custodian' => $box->getAttribute('custodian'),
                'desk' => $open ? $desk : null,
                '_links' => $open
                    ? ['label' => ['href' => "/api/v2/archives/boxes/$id/label?desk=$desk"],
                       'contents' => ['href' => "/api/v2/archives/boxes/$id/contents?desk=$desk"]]
                    : ['label' => ['href' => "/api/v2/archives/boxes/$id/label{?desk}", 'templated' => true]],
            ];
        }
        return Result::json(200, ['series' => $series, 'count' => count($items), 'boxes' => $items],
            array_column($items, 'id'), $expression);
    }

    /** @param list<DOMNode> $nodes */
    private function sectionReply(DOMElement $box, string $desk, string $section, array $nodes, string $expression): Result
    {
        $entries = [];
        foreach ($nodes as $node) {
            if ($node instanceof DOMAttr) {
                $entries[] = ['type' => 'attribute', 'name' => $node->name, 'text' => $node->value];
            } elseif ($node instanceof DOMElement) {
                $children = array_values(array_filter(iterator_to_array($node->childNodes, false),
                    static fn (DOMNode $c): bool => $c instanceof DOMElement));
                foreach ($children === [] ? [$node] : $children as $element) {
                    $entry = ['type' => $element->nodeName, 'text' => self::squash($element->textContent)];
                    foreach ($element->attributes ?? [] as $attribute) {
                        $entry[$attribute->name] = $attribute->value;
                    }
                    $entries[] = $entry;
                }
            } elseif ($node !== null) {
                $entries[] = ['type' => 'text', 'text' => self::squash($node->textContent)];
            }
        }
        if ($entries === []) {
            return Result::jsonError(404, 'not_found', 'That box has no ' . $section . ' section.', $expression,
                'not_found');
        }
        return Result::json(200, ['box' => $box->getAttribute('id'), 'desk' => $desk, 'section' => $section,
            'entries' => $entries], [$box->getAttribute('id')], $expression);
    }

    private static function squash(string $text): string
    {
        return trim((string) preg_replace('/\s+/u', ' ', $text));
    }

    private static function sealed(): Result
    {
        return Result::jsonError(403, 'sealed',
            'This box is sealed under a litigation hold. Only its label can be read.', null, 'forbidden');
    }
}
