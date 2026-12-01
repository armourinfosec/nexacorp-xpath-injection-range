<?php

declare(strict_types=1);

// Baseline data queries (/v1/data/<query>): always the safe implementation.

test('data: departments, documents, archives, announcements, stats', function (): void {
    $server = seeded('vulnerable');
    $departments = data($server, 'departments_list')['result']['departments'];
    $codes = array_column($departments, 'code');
    check(in_array('FIN', $codes, true) && !in_array('CORPDEV', $codes, true), 'published departments only');
    same(['code', 'name', 'head', 'location', 'mission', 'member_count'], array_keys($departments[0]), 'department fields');

    $page1 = data($server, 'documents_list', ['clearance' => 'internal'])['result'];
    $page2 = data($server, 'documents_list', ['clearance' => 'internal', 'page' => '2'])['result'];
    same([25, 25, 1, 2], [count($page1['documents']), $page1['per_page'], $page1['page'], $page2['page']], 'pagination');
    same([], array_values(array_intersect(ids(['result' => $page1]), ids(['result' => $page2]))), 'pages do not overlap');
    same($page1['pages'], (int) ceil($page1['total'] / 25), 'page count');
    $everything = [];
    for ($p = 1; $p <= $page1['pages']; $p++) {
        foreach (data($server, 'documents_list', ['clearance' => 'internal', 'page' => (string) $p])['result']['documents'] as $d) {
            check(in_array($d['classification'], ['public', 'internal'], true), $d['id'] . ' within clearance');
            $everything[] = $d['updated'];
        }
    }
    same($page1['total'], count($everything), 'every visible document on some page');
    $sorted = $everything;
    rsort($sorted);
    same($sorted, $everything, 'newest first across pages');
    $policies = data($server, 'documents_list', ['clearance' => 'internal', 'type' => 'policy'])['result'];
    check($policies['total'] > 0, 'policies listed');
    foreach ($policies['documents'] as $d) {
        same('policy', $d['type'], 'type filter');
    }
    check(in_array('policy', $page1['types'], true) && !in_array('board-pack', $page1['types'], true), 'visible types');

    $stub = data($server, 'document', ['id' => 'DOC-2026-0187', 'clearance' => 'internal'])['result']['document'];
    same(['restricted' => true, 'id' => 'DOC-2026-0187', 'title' => 'Board pack: Project Halcyon, December session',
        'owner' => 'Victoria Ashdown', 'classification' => 'restricted', 'updated' => '2026-11-27'], $stub, 'restricted stub');
    $full = data($server, 'document', ['id' => 'DOC-2026-0187', 'clearance' => 'restricted'])['result']['document'];
    same([false, 'Valuation, financing and integration plan for the proposed acquisition.'],
        [$full['restricted'], $full['summary']], 'full document when cleared');
    $confidential = null;
    foreach (data($server, 'documents_list', ['clearance' => 'confidential'])['result']['documents'] as $d) {
        if ($d['classification'] === 'confidential') {
            $confidential = $d['id'];
            break;
        }
    }
    check($confidential !== null, 'a confidential document exists');
    same('not_found', data($server, 'document', ['id' => (string) $confidential, 'clearance' => 'internal'])['error']['kind'],
        'confidential and not cleared: not found');
    same('not_found', data($server, 'document', ['id' => 'DOC-1999-0001', 'clearance' => 'restricted'])['error']['kind'],
        'unknown document');

    $archives = data($server, 'archives_list')['result']['archives'];
    same(['LH-2025-02', 'LH-2026-01', 'LH-2026-03'], array_column($archives, 'id'), 'archives');
    same(['id', 'matter', 'custodian', 'created', 'item_count'], array_keys($archives[0]), 'archive fields (no passphrase)');

    $announcements = data($server, 'announcements', ['limit' => '5'])['result']['announcements'];
    same(5, count($announcements), 'announcement limit');
    same('2026-11-28', $announcements[0]['date'], 'newest announcement first');

    $stats = data($server, 'stats')['result'];
    same([180, 12, count($departments)], [$stats['documents'], $stats['restricted'], $stats['departments']], 'stats');
    check($stats['policies'] > 10, 'policy count');
});

test('data: audit log reads, appends (snapshot to STATE_DIR) and baseline reset', function (): void {
    $server = server();
    $events = data($server, 'audit', ['limit' => '10'])['result']['events'];
    same([10, 200], [count($events), $events[0]['seq']], 'newest baseline events first');
    same(['seq', 'time', 'actor', 'action', 'ip', 'detail'], array_keys($events[0]), 'event fields');
    $appended = data($server, 'audit_append', ['action' => 'document.view', 'actor' => 'U1104', 'ip' => '10.20.1.4',
        'detail' => 'DOC-2026-0003'])['result']['event'];
    same([201, 'document.view', 'U1104', gmdate('Y-m-d\TH:i:s\Z', T::$now)],
        [$appended['seq'], $appended['action'], $appended['actor'], $appended['time']], 'appended event');
    data($server, 'audit_append', ['action' => 'document.search', 'actor' => 'U1104', 'ip' => '10.20.1.4', 'detail' => 'q=<&>"\'']);
    $latest = data($server, 'audit', ['limit' => '3'])['result']['events'];
    same([202, 201, 200], array_column($latest, 'seq'), 'journal merged with the baseline');
    same('q=<&>"\'', $latest[0]['detail'], 'detail stored verbatim');
    $dirs = dirs($server);
    same(['audit-journal.xml'], array_map('basename', files_below($dirs['state'])), 'one journal file, no temp files left');
    $restarted = server(['state_dir' => $dirs['state']]);
    same(202, data($restarted, 'audit', ['limit' => '1'])['result']['events'][0]['seq'], 'the journal survives a restart');
    same('validation', data($server, 'audit_append', ['action' => 'Bad Action'])['error']['kind'], 'invalid action');
    same([200, ['ok' => true]], control($server, 'POST', 'baseline/reset', []), 'baseline reset');
    same(200, data($server, 'audit', ['limit' => '1'])['result']['events'][0]['seq'], 'journal cleared');
    same([], files_below($dirs['state']), 'STATE_DIR empty after the baseline reset');
});
