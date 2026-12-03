<?php

declare(strict_types=1);

namespace NexaCorp\Intranet\Labs;

use DOMDocument;
use DOMElement;
use DOMNode;
use DOMXPath;
use NexaCorp\Intranet\Parser;
use NexaCorp\Intranet\Registry;
use NexaCorp\Intranet\Result;
use NexaCorp\Intranet\XmlRejected;
use NexaCorp\Intranet\XPathQuote;

/**
 * REST v2 records import preview (rest.records_import_preview): POST /api/v2/documents/import-preview. Before a
 * department imports a batch of scanned records, the preview lists the registry documents each record would
 * duplicate (same department, title starting with the record's label). Clients send JSON
 * {"records": [{"label": "...", "department": "FIN"}]}; the scanning vendor's export is accepted as
 * application/vnd.nexacorp.records+xml: <records><record><label>…</label><department>…</department></record></records>.
 *
 * JSON labels must match the label pattern. A vendor file passes the import screen first (no quote characters,
 * no &apos; or &quot;, no markup declarations, comments or processing instructions, and no "or", "and", "not" or
 * "|" anywhere in the file); its labels are at most 30 characters.
 */
final class RecordsImportPreview implements Lab
{
    public const ID = 'rest-vh-records-import-xml';
    public const DATASET = 'registry.xml';
    public const OPS = ['rest.records_import_preview'];
    public const SEED = [];

    public const JSON_TYPE = 'application/json';
    public const VENDOR_TYPE = 'application/vnd.nexacorp.records+xml';
    public const MAX_LABEL = 30;
    private const MAX_RECORDS = 20;
    private const MAX_MATCHES = 10;
    private const LABEL = '/^[A-Za-z0-9 .,:()&\/-]{1,30}$/';
    /** The import screen: run on the raw text of a vendor file. */
    private const SCREEN = '/[\'"]|&apos;|&quot;|<!|<\?|\|/i';
    private const SCREEN_WORDS = '/\b(?:or|and|not)\b/i';

    private DOMXPath $xpath;
    /** @var list<string> */
    private array $departments;

    public function __construct(DOMDocument $document)
    {
        $this->xpath = new DOMXPath($document);
        $codes = [];
        foreach ($document->getElementsByTagName('department') as $node) {
            $codes[trim($node->textContent)] = true;
        }
        $this->departments = array_keys($codes);
    }

    public static function applySeed(DOMDocument $document, array $seed): void
    {
    }

    public function run(string $op, array $params, string $mode): Result
    {
        $type = strtolower(trim(explode(';', $params['content_type'] ?? '')[0]));
        $body = $params['body'] ?? '';
        if ($type === self::VENDOR_TYPE
            && (preg_match(self::SCREEN, $body) === 1 || preg_match(self::SCREEN_WORDS, $body) === 1)) {
            return self::screened();
        }
        return $mode === 'secure'
            ? $this->previewSecure($type, $body, Registry::clearance($params['clearance'] ?? null))
            : $this->previewVulnerable($type, $body);
    }

    // @region vulnerable
    // Root cause: the import screen (in run(), both builds) looks at the raw vendor file, but the file is XML, whose
    // parser turns character references (&#39; &#111;) into the very characters the screen blocks. The XML labels
    // are only normalised and length-checked after parsing (the label pattern is applied to JSON bodies only), then
    // concatenated into the expression.
    private function previewVulnerable(string $type, string $body): Result
    {
        $records = $this->read($type, $body);
        if ($records instanceof Result) {
            return $records;
        }
        $rows = [];
        $expressions = [];
        foreach ($records as $line => [$label, $department, $format]) {
            $invalid = $format === 'json' ? self::validateLabel($label) : self::checkLength($label);
            $invalid ??= $this->validateDepartment($department);
            if ($invalid !== null) {
                return $invalid;
            }
            $expression = "/registry/document[@classification!='restricted' and department='" . $department
                . "' and starts-with(title,'" . $label . "')]";
            $expressions[] = $expression;
            $nodes = @$this->xpath->query($expression);
            if ($nodes === false) {
                return Result::jsonError(400, 'invalid_record', "Record $line could not be checked.",
                    $expression, 'query_error');
            }
            $rows[] = self::row($line, $label, $department, Registry::newestFirst($nodes));
        }
        return self::respond($rows, implode(' | ', $expressions));
    }
    // @endregion

    // @region secure
    // Defence: the parsed values of every format go through the same validation (label pattern, length,
    // department list), they reach the expression only as DOMXPath::quote() literals, and documents above the
    // caller's clearance (restricted ones included) are removed in code as well.
    private function previewSecure(string $type, string $body, string $clearance): Result
    {
        $records = $this->read($type, $body);
        if ($records instanceof Result) {
            return $records;
        }
        $rows = [];
        $expressions = [];
        foreach ($records as $line => [$label, $department]) {
            $invalid = self::validateLabel($label) ?? $this->validateDepartment($department);
            if ($invalid !== null) {
                return $invalid;
            }
            $expression = "/registry/document[@classification!='restricted' and department="
                . XPathQuote::literal($department) . ' and starts-with(title,' . XPathQuote::literal($label) . ')]';
            $expressions[] = $expression;
            $cleared = array_filter(Registry::newestFirst($this->xpath->query($expression)),
                static fn (DOMElement $d): bool => $d->getAttribute('classification') !== 'restricted'
                    && Registry::cleared($d, $clearance));
            $rows[] = self::row($line, $label, $department, array_values($cleared));
        }
        return self::respond($rows, implode(' | ', $expressions));
    }
    // @endregion

    /** @return array<int, array{0: string, 1: string, 2: string}>|Result line => [label, department, format] */
    private function read(string $type, string $body): array|Result
    {
        $records = [];
        if ($type === self::JSON_TYPE) {
            $data = json_decode($body, true);
            if (!is_array($data) || !is_array($data['records'] ?? null) || !array_is_list($data['records'])) {
                return Result::jsonError(400, 'invalid_request', 'Send {"records": [{"label": …, "department": …}]}.');
            }
            foreach ($data['records'] as $index => $record) {
                if (!is_array($record)) {
                    return Result::jsonError(400, 'invalid_request', 'Each record is an object.');
                }
                $records[$index + 1] = [self::str($record['label'] ?? ''), self::str($record['department'] ?? ''), 'json'];
            }
        } elseif ($type === self::VENDOR_TYPE) {
            try {
                $document = Parser::parse($body);
            } catch (XmlRejected $rejected) {
                return Result::jsonError(400, 'invalid_request', $rejected->reason === Parser::REJECT_DOCTYPE
                    ? 'Document type declarations are not allowed.' : 'The import file is not well-formed XML.');
            }
            $root = $document->documentElement;
            if ($root === null || $root->nodeName !== 'records') {
                return Result::jsonError(400, 'invalid_request', 'The import file must be a records element.');
            }
            $line = 0;
            foreach (Registry::children($root, 'record') as $record) {
                $records[++$line] = [self::normalise(Registry::child($record, 'label')?->textContent ?? ''),
                    self::normalise(Registry::child($record, 'department')?->textContent ?? ''), 'xml'];
            }
        } else {
            return Result::jsonError(415, 'unsupported_media_type',
                'Send the batch as application/json.');
        }
        if ($records === []) {
            return Result::jsonError(400, 'invalid_request', 'The batch has no records.');
        }
        if (count($records) > self::MAX_RECORDS) {
            return Result::jsonError(400, 'too_many_records', 'A preview checks at most 20 records.');
        }
        return $records;
    }

    /** The vendor's labels arrive padded and wrapped: trim them and collapse runs of white space. */
    private static function normalise(string $value): string
    {
        return trim((string) preg_replace('/\s+/u', ' ', $value));
    }

    private static function validateLabel(string $label): ?Result
    {
        if (preg_match(self::LABEL, $label) !== 1) {
            return Result::jsonError(400, 'invalid_label',
                'label: 1 to 30 letters, digits, spaces or . , : ( ) & / -', null, 'validation');
        }
        return null;
    }

    private static function checkLength(string $label): ?Result
    {
        if ($label === '' || mb_strlen($label) > self::MAX_LABEL) {
            return Result::jsonError(400, 'invalid_label', 'label: 1 to 30 characters.', null, 'validation');
        }
        return null;
    }

    private function validateDepartment(string $department): ?Result
    {
        if (!in_array($department, $this->departments, true)) {
            return Result::jsonError(400, 'invalid_department', 'department: a department code from GET /departments.',
                null, 'validation');
        }
        return null;
    }

    private static function screened(): Result
    {
        return Result::jsonError(400, 'rejected_content',
            'The batch contains characters or words that are not allowed in record labels.', null, 'validation');
    }

    private static function str(mixed $value): string
    {
        return is_string($value) ? $value : '';
    }

    /** @param list<DOMElement> $documents @return array<string, mixed> */
    private static function row(int $line, string $label, string $department, array $documents): array
    {
        $matches = array_map([Registry::class, 'summary'], array_slice($documents, 0, self::MAX_MATCHES));
        return ['line' => $line, 'label' => $label, 'department' => $department,
            'status' => $matches === [] ? 'new' : 'duplicate', 'matches' => $matches];
    }

    /** @param list<array<string, mixed>> $rows */
    private static function respond(array $rows, string $expression): Result
    {
        $selected = [];
        foreach ($rows as $row) {
            foreach ($row['matches'] as $match) {
                $selected[$match['id']] = true;
            }
        }
        $duplicates = count(array_filter($rows, static fn (array $r): bool => $r['status'] === 'duplicate'));
        return Result::json(200, ['batch' => ['records' => count($rows), 'duplicates' => $duplicates,
            'new' => count($rows) - $duplicates], 'records' => $rows], array_keys($selected), $expression);
    }
}
