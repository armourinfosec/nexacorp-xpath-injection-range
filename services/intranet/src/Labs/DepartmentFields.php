<?php

declare(strict_types=1);

namespace NexaCorp\Intranet\Labs;

use DOMDocument;
use DOMElement;
use DOMXPath;
use NexaCorp\Intranet\Registry;
use NexaCorp\Intranet\Result;
use NexaCorp\Intranet\XPathQuote;

/**
 * REST v2 department profile with field selection (rest.department):
 * GET /api/v2/departments/{code}?fields=name,head,location
 */
final class DepartmentFields implements Lab
{
    public const ID = 'rest-department-field-selection';
    public const DATASET = 'intranet.xml';
    public const OPS = ['rest.department'];
    public const SEED = ['approval_code'];

    /** The documented fields, and the server-owned expression behind each. */
    public const FIELDS = [
        'name' => 'string(name)',
        'head' => 'string(head)',
        'location' => 'string(location)',
        'mission' => 'string(mission)',
        'cost-centre' => 'string(cost-centre)',
    ];
    private const DEFAULT_FIELDS = 'name,head,location';
    private const MAX_FIELDS = 10;
    private const SEEDED_CENTRE = 'CC-700';

    private DOMXPath $xpath;

    public function __construct(DOMDocument $document)
    {
        $this->xpath = new DOMXPath($document);
    }

    public static function applySeed(DOMDocument $document, array $seed): void
    {
        foreach ((new DOMXPath($document))->query('/intranet/finance/cost-centres/cost-centre') as $centre) {
            if ($centre instanceof DOMElement && $centre->getAttribute('code') === self::SEEDED_CENTRE) {
                Registry::child($centre, 'approval')?->setAttribute('code', $seed['approval_code'] ?? '');
            }
        }
    }

    public function run(string $op, array $params, string $mode): Result
    {
        $code = $params['code'] ?? '';
        $lookup = '/intranet/departments/department[@code=' . XPathQuote::literal($code) . " and @published='true']";
        $department = $this->xpath->query($lookup)->item(0);
        if (!$department instanceof DOMElement) {
            return Result::jsonError(404, 'not_found', 'There is no department with that code.', $lookup, 'not_found');
        }
        $fields = array_map('trim', explode(',', ($params['fields'] ?? '') !== '' ? $params['fields'] : self::DEFAULT_FIELDS));
        if (count($fields) > self::MAX_FIELDS) {
            return Result::jsonError(400, 'invalid_fields', 'Ask for at most ' . self::MAX_FIELDS . ' fields.', $lookup);
        }
        $values = $mode === 'secure' ? $this->fieldsSecure($department, $fields) : $this->fieldsVulnerable($department, $fields);
        if ($values instanceof Result) {
            return $values;
        }
        return Result::json(200, ['code' => $code, 'fields' => $values], [$code], $lookup);
    }

    // @region vulnerable
    // Root cause: each requested field name is used as the path of string(...), evaluated from the department
    // element. Nothing limits it to the documented fields, so a "field" can be any expression.
    /** @param list<string> $fields */
    private function fieldsVulnerable(DOMElement $department, array $fields): array|Result
    {
        $values = [];
        foreach ($fields as $field) {
            $expression = 'string(' . $field . ')';
            $value = @$this->xpath->evaluate($expression, $department);
            if ($value === false) {
                return Result::jsonError(400, 'invalid_fields', 'The field "' . $field . '" could not be read.',
                    $expression, 'query_error');
            }
            $values[$field] = is_string($value) ? $value : (string) $value;
        }
        return $values;
    }
    // @endregion

    // @region secure
    // Defence: field names are keys into an allowlist of server-owned expressions; anything else is a 400.
    /** @param list<string> $fields */
    private function fieldsSecure(DOMElement $department, array $fields): array|Result
    {
        $values = [];
        foreach ($fields as $field) {
            if (!array_key_exists($field, self::FIELDS)) {
                return Result::jsonError(400, 'invalid_fields',
                    'Unknown field. Use ' . implode(', ', array_keys(self::FIELDS)) . '.');
            }
            $values[$field] = (string) $this->xpath->evaluate(self::FIELDS[$field], $department);
        }
        return $values;
    }
    // @endregion
}
