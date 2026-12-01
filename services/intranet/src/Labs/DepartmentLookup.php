<?php

declare(strict_types=1);

namespace NexaCorp\Intranet\Labs;

use DOMDocument;
use DOMElement;
use DOMXPath;
use NexaCorp\Intranet\Registry;
use NexaCorp\Intranet\Result;

/** Department pages from the intranet CMS: a department code in, the department's page out. */
final class DepartmentLookup implements Lab
{
    public const ID = 'basic-department-lookup';
    public const DATASET = 'intranet.xml';
    public const OPS = ['departments.lookup'];
    public const SEED = [];

    private DOMXPath $xpath;

    public function __construct(DOMDocument $document)
    {
        $this->xpath = new DOMXPath($document);
    }

    public static function applySeed(DOMDocument $document, array $seed): void
    {
    }

    public function run(string $op, array $params, string $mode): Result
    {
        $code = $params['code'] ?? '';
        [$expression, $department] = $mode === 'secure' ? $this->findSecure($code) : $this->findVulnerable($code);
        if (!$department instanceof DOMElement) {
            return Result::error('not_found', "We couldn't find that department.", $expression);
        }
        $page = self::render($department);
        return Result::ok(['department' => $page], [$page['code']], $expression);
    }

    // @region vulnerable
    // Root cause: the code is concatenated into the predicate, and showing only the first match does not limit
    // what an injected condition can select.
    private function findVulnerable(string $code): array
    {
        $expression = "/intranet/departments/department[@code='" . $code . "' and @published='true']";
        $nodes = $this->xpath->query($expression);
        return [$expression, $nodes === false ? null : $nodes->item(0)];
    }
    // @endregion

    // @region secure
    // Defence: DOMXPath has no variables, so the expression is constant and the code is compared in PHP.
    private function findSecure(string $code): array
    {
        $expression = "/intranet/departments/department[@published='true']";
        if (preg_match('/^[A-Z]{2,10}$/', $code) !== 1) {
            return [$expression, null]; // format check: a second layer only
        }
        foreach ($this->xpath->query($expression) as $department) {
            if ($department->getAttribute('code') === $code) {
                return [$expression, $department];
            }
        }
        return [$expression, null];
    }
    // @endregion

    /** @return array<string, mixed> */
    private static function render(DOMElement $department): array
    {
        $head = Registry::child($department, 'head');
        $members = Registry::child($department, 'members');
        $page = Registry::child($department, 'page');
        return [
            'code' => $department->getAttribute('code'),
            'name' => Registry::text($department, 'name'),
            'head' => trim($head?->textContent ?? ''),
            'head_title' => $head?->getAttribute('title') ?? '',
            'cost_centre' => Registry::text($department, 'cost-centre'),
            'location' => Registry::text($department, 'location'),
            'mission' => Registry::text($department, 'mission'),
            'members' => array_map(static fn (DOMElement $member): array => [
                'id' => $member->getAttribute('ref'),
                'display' => trim($member->textContent),
                'title' => $member->getAttribute('title'),
            ], $members === null ? [] : Registry::children($members, 'member')),
            'page' => array_map(static fn (DOMElement $p): string => trim($p->textContent),
                $page === null ? [] : Registry::children($page, 'p')),
        ];
    }
}
