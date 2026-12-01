<?php

declare(strict_types=1);

namespace NexaCorp\Intranet\Labs;

use DomainException;
use DOMDocument;
use DOMXPath;
use NexaCorp\Intranet\Registry;
use NexaCorp\Intranet\Result;
use NexaCorp\Intranet\XPathQuote;

/** Records managers' expert search over the registry, and the legal-hold archive unlock form. */
final class ExpertSearch implements Lab
{
    public const ID = 'xpath1-expert-search-axes';
    public const DATASET = 'registry.xml';
    public const OPS = ['documents.expert_search', 'archives.unlock'];
    public const SEED = ['passphrase'];

    private const LOCKED_ARCHIVE = 'LH-2026-03';
    private const NOT_UNDERSTOOD = "Your filter couldn't be understood.";
    private const MAX_DEPTH = 10;

    private DOMXPath $xpath;
    /** @var list<array{0: string, 1: string}> tokens of the filter being parsed: [kind, text] */
    private array $tokens = [];
    private int $position = 0;

    public function __construct(DOMDocument $document)
    {
        $this->xpath = new DOMXPath($document);
    }

    public static function applySeed(DOMDocument $document, array $seed): void
    {
        $registry = new DOMXPath($document);
        $archive = Registry::byId($registry->query('/registry/archives/archive'), self::LOCKED_ARCHIVE);
        $archive?->setAttribute('passphrase', $seed['passphrase'] ?? '');
    }

    public function run(string $op, array $params, string $mode): Result
    {
        if ($op === 'archives.unlock') {
            return $this->unlock($params['id'] ?? '', $params['passphrase'] ?? '');
        }
        $filter = trim($params['filter'] ?? '');
        if ($filter === '') {
            return Result::error('validation', "Enter a filter, for example type='policy'.");
        }
        try {
            $expression = $mode === 'secure' ? $this->expressionSecure($filter) : $this->expressionVulnerable($filter);
        } catch (DomainException $refused) {
            return Result::error('validation', $refused->getMessage());
        }
        $nodes = $this->xpath->query($expression);
        if ($nodes === false) {
            return Result::error('validation', self::NOT_UNDERSTOOD, $expression);
        }
        $documents = Registry::listing($nodes, Registry::clearance($params['clearance'] ?? null));
        return Result::ok(['documents' => $documents], array_column($documents, 'id'), $expression);
    }

    // @region vulnerable
    // Root cause: the filter is a user-written XPath predicate guarded by a denylist. Axes such as
    // following:: reach other records without '/' or '|'.
    private function expressionVulnerable(string $filter): string
    {
        if (preg_match('#/|\||document\s*\(|doc\s*\(#i', $filter) === 1) {
            throw new DomainException("Expert filters can't contain '/', '|' or document functions.");
        }
        return "/registry/document[@classification!='restricted'][" . $filter . "]";
    }
    // @endregion

    // @region secure
    // Defence: the filter is parsed by a small allowlisted grammar and the XPath is assembled from fixed
    // fragments, with every string inserted as a DOMXPath::quote() literal. Anything else is refused.
    //   expr := term (("and" | "or") term)*
    //   term := "(" expr ")" | "not" "(" expr ")" | ("contains" | "starts-with") "(" field "," string ")"
    //         | field ("=" | "!=" | "<" | "<=" | ">" | ">=") (string | number)
    private const FIELDS = ['type' => 'type', 'owner' => 'owner', 'title' => 'title', 'keywords' => 'keywords',
        'version' => 'version', 'status' => 'status', 'department' => 'department', 'updated' => 'updated'];
    private const OPERATORS = ['=' => '=', '!=' => '!=', '<' => '<', '<=' => '<=', '>' => '>', '>=' => '>='];
    private const FUNCTIONS = ['contains' => 'contains', 'starts-with' => 'starts-with'];

    private function expressionSecure(string $filter): string
    {
        $this->tokens = self::tokenize($filter);
        $this->position = 0;
        $built = $this->expr(0);
        if ($this->peek()[0] !== 'end') {
            throw new DomainException(self::NOT_UNDERSTOOD);
        }
        return "/registry/document[@classification!='restricted'][" . $built . "]";
    }

    private function expr(int $depth): string
    {
        $built = $this->term($depth);
        while (in_array($this->peek(), [['name', 'and'], ['name', 'or']], true)) {
            $built .= $this->take()[1] === 'and' ? ' and ' : ' or ';
            $built .= $this->term($depth);
        }
        return $built;
    }

    private function term(int $depth): string
    {
        if ($depth > self::MAX_DEPTH) {
            throw new DomainException(self::NOT_UNDERSTOOD);
        }
        [$kind, $text] = $this->take();
        if ([$kind, $text] === ['punct', '(']) {
            $inner = $this->expr($depth + 1);
            $this->expect(')');
            return '(' . $inner . ')';
        }
        if ([$kind, $text] === ['name', 'not']) {
            $this->expect('(');
            $inner = $this->expr($depth + 1);
            $this->expect(')');
            return 'not(' . $inner . ')';
        }
        if ($kind === 'name' && isset(self::FUNCTIONS[$text])) {
            $this->expect('(');
            $field = $this->field($this->take());
            $this->expect(',');
            $value = $this->literal(['string']);
            $this->expect(')');
            return self::FUNCTIONS[$text] . '(' . $field . ', ' . $value . ')';
        }
        $field = $this->field([$kind, $text]);
        [$kind, $operator] = $this->take();
        if ($kind !== 'op' || !isset(self::OPERATORS[$operator])) {
            throw new DomainException(self::NOT_UNDERSTOOD);
        }
        return $field . ' ' . self::OPERATORS[$operator] . ' ' . $this->literal(['string', 'number']);
    }

    /** @param array{0: string, 1: string} $token */
    private function field(array $token): string
    {
        if ($token[0] !== 'name' || !isset(self::FIELDS[$token[1]])) {
            throw new DomainException(self::NOT_UNDERSTOOD);
        }
        return self::FIELDS[$token[1]];
    }

    /** @param list<string> $kinds */
    private function literal(array $kinds): string
    {
        [$kind, $text] = $this->take();
        if (!in_array($kind, $kinds, true)) {
            throw new DomainException(self::NOT_UNDERSTOOD);
        }
        return $kind === 'number' ? $text : XPathQuote::literal($text); // numbers match \d+(\.\d+)? only
    }
    // @endregion

    /**
     * Splits a filter into tokens: 'string' or "string", number (\d+(\.\d+)?), name ([a-z][a-z-]*),
     * op (= != < <= > >=) and punct (( ) ,). Any other character refuses the filter.
     *
     * @return list<array{0: string, 1: string}>
     */
    private static function tokenize(string $filter): array
    {
        $pattern = '/\G\s*(?:\'([^\']*)\'|"([^"]*)"|(\d+(?:\.\d+)?)|([a-z][a-z-]*)|(!=|<=|>=|=|<|>)|([(),]))/';
        $tokens = [];
        $offset = 0;
        while (preg_match($pattern, $filter, $match, PREG_UNMATCHED_AS_NULL, $offset) === 1) {
            $offset += strlen($match[0]);
            $tokens[] = match (true) {
                $match[1] !== null => ['string', $match[1]],
                $match[2] !== null => ['string', $match[2]],
                $match[3] !== null => ['number', $match[3]],
                $match[4] !== null => ['name', $match[4]],
                $match[5] !== null => ['op', $match[5]],
                default => ['punct', (string) $match[6]],
            };
        }
        if (trim(substr($filter, $offset)) !== '') {
            throw new DomainException(self::NOT_UNDERSTOOD);
        }
        return $tokens;
    }

    /** @return array{0: string, 1: string} */
    private function peek(): array
    {
        return $this->tokens[$this->position] ?? ['end', ''];
    }

    /** @return array{0: string, 1: string} */
    private function take(): array
    {
        $token = $this->peek();
        $this->position++;
        return $token;
    }

    private function expect(string $punct): void
    {
        if ($this->take() !== ['punct', $punct]) {
            throw new DomainException(self::NOT_UNDERSTOOD);
        }
    }

    /** Unlock form (rate limited by the server): the archive is found by a constant expression. */
    private function unlock(string $id, string $passphrase): Result
    {
        $expression = '/registry/archives/archive';
        $archive = Registry::byId($this->xpath->query($expression), $id);
        if ($archive === null) {
            return Result::error('not_found', "We couldn't find that archive.", $expression);
        }
        $expected = $archive->getAttribute('passphrase');
        if ($expected === '' || !hash_equals($expected, trim($passphrase))) {
            return Result::error('invalid_code', "That passphrase isn't valid.", $expression);
        }
        return Result::ok(['archive' => Registry::archive($archive, true)], [$id], $expression,
            ['type' => 'archive.unlocked', 'object' => $id]);
    }
}
