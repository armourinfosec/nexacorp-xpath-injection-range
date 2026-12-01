<?php

declare(strict_types=1);

namespace NexaCorp\Intranet;

use DOMElement;
use DOMXPath;

/**
 * Baseline reads and audit writes for the portal's ordinary pages (/v1/data/<query>). Always the safe
 * implementation: constant expressions only, every input compared in PHP, never mode-dependent.
 */
final class Data
{
    public const QUERIES = ['departments_list', 'documents_list', 'document', 'archives_list', 'announcements',
        'stats', 'audit', 'audit_append'];

    private const PAGE_SIZE = 25;

    /** @var array<string, DOMXPath> */
    private array $loaded = [];

    public function __construct(private readonly string $dataDir, private readonly Store $store)
    {
    }

    /** @param array<string, string> $params */
    public function run(string $query, array $params): Result
    {
        return match ($query) {
            'departments_list' => $this->departments(),
            'documents_list' => $this->documents($params),
            'document' => $this->document($params),
            'archives_list' => $this->archives(),
            'announcements' => $this->announcements($params),
            'stats' => $this->stats(),
            'audit' => $this->audit($params),
            'audit_append' => $this->auditAppend($params),
        };
    }

    private function departments(): Result
    {
        $rows = [];
        foreach ($this->xpath('intranet.xml')->query("/intranet/departments/department[@published='true']") as $department) {
            $members = Registry::child($department, 'members');
            $rows[] = [
                'code' => $department->getAttribute('code'),
                'name' => Registry::text($department, 'name'),
                'head' => Registry::text($department, 'head'),
                'location' => Registry::text($department, 'location'),
                'mission' => Registry::text($department, 'mission'),
                'member_count' => $members === null ? 0 : count(Registry::children($members, 'member')),
            ];
        }
        return Result::ok(['departments' => $rows], [], null);
    }

    /** @param array<string, string> $params */
    private function documents(array $params): Result
    {
        $clearance = Registry::clearance($params['clearance'] ?? null);
        $type = $params['type'] ?? '';
        $visible = array_values(array_filter(
            Registry::newestFirst($this->xpath('registry.xml')->query('/registry/document')),
            static fn (DOMElement $d): bool => Registry::cleared($d, $clearance),
        ));
        $types = array_values(array_unique(array_map(static fn (DOMElement $d): string => Registry::text($d, 'type'), $visible)));
        sort($types);
        if ($type !== '') {
            $visible = array_values(array_filter($visible, static fn (DOMElement $d): bool => Registry::text($d, 'type') === $type));
        }
        $total = count($visible);
        $pages = max(1, (int) ceil($total / self::PAGE_SIZE));
        $page = min($pages, max(1, (int) ($params['page'] ?? '1')));
        $slice = array_slice($visible, ($page - 1) * self::PAGE_SIZE, self::PAGE_SIZE);
        return Result::ok([
            'documents' => array_map([Registry::class, 'summary'], $slice),
            'page' => $page,
            'pages' => $pages,
            'per_page' => self::PAGE_SIZE,
            'total' => $total,
            'types' => $types,
        ], [], null);
    }

    /** @param array<string, string> $params */
    private function document(array $params): Result
    {
        $clearance = Registry::clearance($params['clearance'] ?? null);
        $document = Registry::byId($this->xpath('registry.xml')->query('/registry/document'), $params['id'] ?? '');
        if ($document !== null && Registry::cleared($document, $clearance)) {
            $full = Registry::full($document) + ['status' => Registry::text($document, 'status'), 'restricted' => false];
            return Result::ok(['document' => $full], [], null);
        }
        if ($document !== null && $document->getAttribute('classification') === 'restricted') {
            // Not cleared: enough for the page to offer the release form, nothing more.
            return Result::ok(['document' => [
                'restricted' => true,
                'id' => $document->getAttribute('id'),
                'title' => Registry::text($document, 'title'),
                'owner' => Registry::text($document, 'owner'),
                'classification' => 'restricted',
                'updated' => Registry::text($document, 'updated'),
            ]], [], null);
        }
        return Result::error('not_found', "We couldn't find that document.");
    }

    private function archives(): Result
    {
        $rows = [];
        foreach ($this->xpath('registry.xml')->query('/registry/archives/archive') as $archive) {
            $rows[] = Registry::archive($archive, false);
        }
        return Result::ok(['archives' => $rows], [], null);
    }

    /** @param array<string, string> $params */
    private function announcements(array $params): Result
    {
        $limit = self::limit($params, 10, 50);
        $rows = [];
        foreach ($this->xpath('intranet.xml')->query('/intranet/announcements/announcement') as $announcement) {
            $rows[] = [
                'id' => $announcement->getAttribute('id'),
                'date' => $announcement->getAttribute('date'),
                'department' => $announcement->getAttribute('department'),
                'title' => Registry::text($announcement, 'title'),
                'body' => Registry::text($announcement, 'body'),
            ];
        }
        usort($rows, static fn (array $a, array $b): int => [$b['date'], $a['id']] <=> [$a['date'], $b['id']]);
        return Result::ok(['announcements' => array_slice($rows, 0, $limit)], [], null);
    }

    private function stats(): Result
    {
        $registry = $this->xpath('registry.xml');
        $intranet = $this->xpath('intranet.xml');
        return Result::ok([
            'documents' => (int) $registry->evaluate('count(/registry/document)'),
            'policies' => (int) $registry->evaluate("count(/registry/document[type='policy'])"),
            'restricted' => (int) $registry->evaluate("count(/registry/document[@classification='restricted'])"),
            'departments' => (int) $intranet->evaluate("count(/intranet/departments/department[@published='true'])"),
            'archives' => (int) $registry->evaluate('count(/registry/archives/archive)'),
        ], [], null);
    }

    /** @param array<string, string> $params */
    private function audit(array $params): Result
    {
        $limit = self::limit($params, 50, 200);
        $events = [];
        foreach ($this->xpath('audit-log.xml')->query('/audit-log/event') as $event) {
            $events[] = self::event([
                'seq' => $event->getAttribute('seq'),
                'time' => $event->getAttribute('time'),
                'actor' => $event->getAttribute('actor'),
                'action' => $event->getAttribute('action'),
                'ip' => $event->getAttribute('ip'),
                'detail' => $event->getAttribute('detail'),
            ]);
        }
        foreach ($this->store->journalEvents() as $event) {
            $events[] = self::event($event);
        }
        usort($events, static fn (array $a, array $b): int => $b['seq'] <=> $a['seq']);
        return Result::ok(['events' => array_slice($events, 0, $limit)], [], null);
    }

    /** @param array<string, string> $params */
    private function auditAppend(array $params): Result
    {
        $action = $params['action'] ?? '';
        if (preg_match('/^[a-z][a-z0-9_.-]{0,63}$/', $action) !== 1) {
            return Result::error('validation', "That action isn't valid.");
        }
        foreach (['actor' => 64, 'ip' => 64, 'detail' => 512] as $name => $max) {
            if (mb_strlen($params[$name] ?? '') > $max) {
                return Result::error('validation', 'That value is too long.');
            }
        }
        $base = 0;
        foreach ($this->xpath('audit-log.xml')->query('/audit-log/event') as $event) {
            $base = max($base, (int) $event->getAttribute('seq'));
        }
        $time = $this->store->isoTime();
        $event = $this->store->appendJournal(static fn (int $count): array => [
            'seq' => (string) ($base + $count + 1),
            'time' => $time,
            'actor' => $params['actor'] ?? '',
            'action' => $action,
            'ip' => $params['ip'] ?? '',
            'detail' => $params['detail'] ?? '',
        ]);
        return Result::ok(['event' => self::event($event)], [], null);
    }

    /** @param array<string, string> $raw @return array<string, int|string> */
    private static function event(array $raw): array
    {
        return [
            'seq' => (int) ($raw['seq'] ?? 0),
            'time' => $raw['time'] ?? '',
            'actor' => $raw['actor'] ?? '',
            'action' => $raw['action'] ?? '',
            'ip' => $raw['ip'] ?? '',
            'detail' => $raw['detail'] ?? '',
        ];
    }

    /** @param array<string, string> $params */
    private static function limit(array $params, int $default, int $max): int
    {
        $limit = (int) ($params['limit'] ?? $default);
        return $limit < 1 ? $default : min($limit, $max);
    }

    private function xpath(string $file): DOMXPath
    {
        return $this->loaded[$file] ??= new DOMXPath(Parser::parseFile($this->dataDir . '/' . $file));
    }
}
