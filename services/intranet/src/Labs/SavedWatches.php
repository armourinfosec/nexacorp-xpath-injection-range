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
use NexaCorp\Intranet\Store;
use NexaCorp\Intranet\XPathQuote;

/**
 * Workplace GraphQL document watches: Mutation.saveWatch (gql.save_watch) stores a watch, an input object with
 * nested criteria; Query.myWatches (gql.my_watches) lists the caller's watches; Watch.matches
 * (gql.watch_matches) runs a stored watch over the registry. Watches report titles of new and updated documents
 * up to confidential; restricted documents are never reported.
 */
final class SavedWatches implements Lab, Stateful
{
    public const ID = 'graphql-saved-watch-input';
    public const DATASET = 'registry.xml';
    public const OPS = ['gql.save_watch', 'gql.my_watches', 'gql.watch_matches'];
    public const SEED = [];

    /** Watches kept per person (the oldest goes first) and in the whole store. */
    public const MAX_PER_PERSON = 20;
    private const MAX_STORED = 500;
    private const MAX_MATCHES = 25;
    private const MAX_CHARS = 200;
    private const KEYWORDS = '/^[A-Za-z0-9 ._-]{0,60}$/';
    /** The watch run's scope: every classification below restricted. */
    private const SCOPE = 'confidential';

    private DOMXPath $xpath;
    private ?Store $store = null;

    public function __construct(DOMDocument $document)
    {
        $this->xpath = new DOMXPath($document);
    }

    public static function applySeed(DOMDocument $document, array $seed): void
    {
    }

    public function useStore(Store $store): void
    {
        $this->store = $store;
    }

    public function run(string $op, array $params, string $mode): Result
    {
        $actor = $params['actor'] ?? '';
        if ($actor === '' || $this->store === null) {
            return Result::error('unauthenticated', 'Sign in to use document watches.');
        }
        if ($op === 'gql.save_watch') {
            return $this->save(GraphQL::args($params)['input'] ?? null, $actor, $mode);
        }
        if ($op === 'gql.my_watches') {
            return GraphQL::data(array_map([self::class, 'shape'], $this->watches($actor)));
        }
        $id = GraphQL::parent($params)['id'] ?? null;
        $watch = null;
        foreach ($this->watches($actor) as $candidate) {
            $watch = $candidate->getAttribute('id') === $id ? $candidate : $watch;
        }
        if ($watch === null) {
            return GraphQL::data([]);
        }
        $criteria = ['department' => Registry::text($watch, 'department'), 'keywords' => Registry::text($watch, 'keywords')];
        return $mode === 'secure' ? $this->matchesSecure($criteria) : $this->matchesVulnerable($criteria);
    }

    private function save(mixed $input, string $actor, string $mode): Result
    {
        $input = is_array($input) ? $input : [];
        $criteria = is_array($input['criteria'] ?? null) ? $input['criteria'] : [];
        $name = $input['name'] ?? null;
        $keywords = $criteria['keywords'] ?? '';
        if (!is_string($name) || trim($name) === '' || mb_strlen(trim($name)) > 60) {
            return Result::error('validation', 'input.name: 1 to 60 characters.');
        }
        if (!is_string($criteria['department'] ?? null) || !is_string($keywords)) {
            return Result::error('validation', 'input.criteria: a department is required.');
        }
        $watch = ['name' => trim($name), 'department' => trim($criteria['department']), 'keywords' => trim($keywords)];
        foreach ($watch as $field => $value) {
            // Stored as XML text: control characters cannot be written, and the store keeps values short.
            if (preg_match('/[\x00-\x08\x0B\x0C\x0E-\x1F\x7F]/', $value) === 1 || mb_strlen($value) > self::MAX_CHARS) {
                return Result::error('validation', "input: $field is not a valid value.");
            }
        }
        $problem = $mode === 'secure' ? $this->checkSecure($watch) : self::checkVulnerable($watch);
        if ($problem !== null) {
            return Result::error('validation', $problem);
        }
        $created = $this->store->isoTime();
        $saved = $this->store->updateLabRecords(self::ID, static function (?DOMDocument $records) use ($actor, $watch, $created): array {
            return self::append($records, $actor, $watch, $created);
        });
        return GraphQL::data(self::shape($saved));
    }

    // @region vulnerable
    // Root cause: the criteria of a watch are only checked for presence and length when it is saved, stored as
    // given, and pasted into the watch run's expression when the watch is read back. A quote in a stored value
    // ends the literal it lands in, and the rest of the value becomes part of the query.
    /** @param array{name: string, department: string, keywords: string} $watch */
    private static function checkVulnerable(array $watch): ?string
    {
        if ($watch['department'] === '') {
            return 'input.criteria.department: choose a department.';
        }
        return mb_strlen($watch['keywords']) > 120 ? 'input.criteria.keywords: up to 120 characters.' : null;
    }

    /** @param array{department: string, keywords: string} $criteria */
    private function matchesVulnerable(array $criteria): Result
    {
        $expression = "/registry/document[@classification!='restricted' and department='" . $criteria['department']
            . "' and contains(keywords,'" . $criteria['keywords'] . "')]";
        $nodes = @$this->xpath->query($expression);
        if ($nodes === false) {
            return Result::error('query_error', 'The watch could not be run.', $expression);
        }
        return self::matchList($nodes, $expression);
    }
    // @endregion

    // @region secure
    // Defence: the criteria are validated when the watch is saved (a department code from the registry, plain
    // keywords) and enter the expression only as DOMXPath::quote() literals when it runs, so a watch stored before
    // the fix cannot change the query either. Restricted documents are removed in code as well.
    /** @param array{name: string, department: string, keywords: string} $watch */
    private function checkSecure(array $watch): ?string
    {
        if (!in_array($watch['department'], $this->departments(), true)) {
            return 'input.criteria.department: not a known department code.';
        }
        if (preg_match(self::KEYWORDS, $watch['keywords']) !== 1) {
            return 'input.criteria.keywords: up to 60 letters, digits, spaces, dots, dashes or underscores.';
        }
        return null;
    }

    /** @param array{department: string, keywords: string} $criteria */
    private function matchesSecure(array $criteria): Result
    {
        $expression = "/registry/document[@classification!='restricted' and department="
            . XPathQuote::literal($criteria['department']) . ' and contains(keywords,'
            . XPathQuote::literal($criteria['keywords']) . ')]';
        $inScope = array_filter(iterator_to_array($this->xpath->query($expression), false),
            static fn (DOMNode $d): bool => $d instanceof DOMElement && Registry::cleared($d, self::SCOPE));
        return self::matchList($inScope, $expression);
    }
    // @endregion

    /** @return list<string> the department codes that own documents in the registry */
    private function departments(): array
    {
        $codes = [];
        foreach ($this->xpath->query('/registry/document/department') as $node) {
            $codes[trim($node->textContent)] = true;
        }
        return array_keys($codes);
    }

    /** @return list<DOMElement> the caller's watches, newest first */
    private function watches(string $actor): array
    {
        $records = $this->store->labRecords(self::ID);
        $mine = [];
        foreach ($records?->documentElement->childNodes ?? [] as $node) {
            if ($node instanceof DOMElement && $node->nodeName === 'watch' && $node->getAttribute('owner') === $actor) {
                $mine[] = $node;
            }
        }
        return array_reverse($mine);
    }

    /**
     * Adds a watch to the records (a watch with the same name and owner is replaced; the oldest go first past the
     * limits) and returns the new record.
     *
     * @param array{name: string, department: string, keywords: string} $watch
     * @return array{0: DOMDocument, 1: DOMElement}
     */
    private static function append(?DOMDocument $records, string $actor, array $watch, string $created): array
    {
        if ($records === null) {
            $records = new DOMDocument('1.0', 'UTF-8');
            $records->appendChild($records->createElement('watches'))->setAttribute('next', '1001');
        }
        $root = $records->documentElement;
        $mine = [];
        foreach (iterator_to_array($root->childNodes, false) as $node) {
            if (!$node instanceof DOMElement || $node->getAttribute('owner') !== $actor) {
                continue;
            }
            if (Registry::text($node, 'name') === $watch['name']) {
                $root->removeChild($node);
            } else {
                $mine[] = $node;
            }
        }
        foreach (array_slice($mine, 0, max(0, count($mine) - self::MAX_PER_PERSON + 1)) as $old) {
            $root->removeChild($old);
        }
        $all = iterator_to_array($records->getElementsByTagName('watch'), false);
        foreach (array_slice($all, 0, max(0, count($all) - self::MAX_STORED + 1)) as $old) {
            $root->removeChild($old);
        }
        $next = max(1001, (int) $root->getAttribute('next'));
        $root->setAttribute('next', (string) ($next + 1));
        $element = $root->appendChild($records->createElement('watch'));
        $element->setAttribute('id', 'WCH-' . $next);
        $element->setAttribute('owner', $actor);
        $element->setAttribute('created', $created);
        foreach ($watch as $field => $value) {
            $element->appendChild($records->createElement($field))->appendChild($records->createTextNode($value));
        }
        return [$records, $element];
    }

    /** @return array<string, mixed> a Watch as the schema shapes it (matches has its own resolver) */
    private static function shape(DOMElement $watch): array
    {
        $keywords = Registry::text($watch, 'keywords');
        return [
            'id' => $watch->getAttribute('id'),
            'name' => Registry::text($watch, 'name'),
            'criteria' => ['department' => Registry::text($watch, 'department'), 'keywords' => $keywords === '' ? null : $keywords],
            'created' => $watch->getAttribute('created'),
        ];
    }

    /** @param iterable<DOMNode> $nodes */
    private static function matchList(iterable $nodes, string $expression): Result
    {
        $documents = array_slice(Registry::newestFirst($nodes), 0, self::MAX_MATCHES);
        $matches = array_map(static fn (DOMElement $d): array => ['id' => $d->getAttribute('id'),
            'title' => Registry::text($d, 'title'), 'updated' => Registry::text($d, 'updated')], $documents);
        return GraphQL::data($matches, array_column($matches, 'id'), $expression);
    }
}
