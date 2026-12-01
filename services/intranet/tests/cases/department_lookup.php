<?php

declare(strict_types=1);

// INJ-02 · Department lookup (departments.lookup).

test('INJ-02 parity: every published department renders identically in both modes', function (): void {
    $vulnerable = seeded('vulnerable');
    $secure = seeded('secure');
    $codes = array_column(data($vulnerable, 'departments_list')['result']['departments'], 'code');
    check(count($codes) >= 10, 'published departments listed');
    foreach ($codes as $code) {
        $v = op($vulnerable, 'departments.lookup', ['code' => $code]);
        $s = op($secure, 'departments.lookup', ['code' => $code]);
        same(true, $v['ok'], "$code found (vulnerable)");
        same(comparable($v), comparable($s), "$code identical in both modes");
        same([$code], $s['meta']['selected'], "$code selected");
    }
    $finance = op($secure, 'departments.lookup', ['code' => 'FIN'])['result']['department'];
    same(['FIN', 'Finance', 'Priya Natarajan', 'Chief Financial Officer', 'CC-200'],
        [$finance['code'], $finance['name'], $finance['head'], $finance['head_title'], $finance['cost_centre']], 'FIN page');
    same(['code', 'name', 'head', 'head_title', 'cost_centre', 'location', 'mission', 'members', 'page'],
        array_keys($finance), 'department fields');
    check(count($finance['members']) > 3, 'FIN members');
    same(['id', 'display', 'title'], array_keys($finance['members'][0]), 'member fields');
    same(2, count($finance['page']), 'FIN page paragraphs');
    foreach (['CORPDEV', 'fin', 'ZZZ', '', 'FINANCE'] as $code) {
        foreach (['vulnerable' => $vulnerable, 'secure' => $secure] as $mode => $server) {
            $r = op($server, 'departments.lookup', ['code' => $code]);
            same([false, 'not_found', "We couldn't find that department."],
                [$r['ok'], $r['error']['kind'] ?? null, $r['error']['message'] ?? null], "'$code' ($mode)");
        }
    }
});

test('INJ-02 exploit works in vulnerable mode', function (): void {
    $server = seeded('vulnerable');
    $r = op($server, 'departments.lookup', ['code' => "x' or @published='false' or 'a'='b"]);
    same(true, $r['ok'], 'unpublished department returned');
    same(['CORPDEV'], $r['meta']['selected'], 'selected');
    same('Corporate Development', $r['result']['department']['name'], 'name');
    check(str_contains(implode(' ', $r['result']['department']['page']), 'Halcyon'), 'the CORPDEV page is rendered');
    same("/intranet/departments/department[@code='x' or @published='false' or 'a'='b' and @published='true']",
        $r['meta']['expression'], 'evaluated expression');
    same('vulnerable', $r['meta']['mode'], 'meta.mode');

    $first = op($server, 'departments.lookup', ['code' => "x' or '1'='1"]);
    same(['EXEC'], $first['meta']['selected'], "x' or '1'='1 selects the first published department");

    $broken = op($server, 'departments.lookup', ['code' => "'"]);
    same('not_found', $broken['error']['kind'], 'a broken expression reads as not found');
});

test('INJ-02 exploit fails in secure mode', function (): void {
    $server = seeded('secure');
    foreach (["x' or @published='false' or 'a'='b", "x' or '1'='1", "'", "CORPDEV' or 'a'='a"] as $payload) {
        $r = op($server, 'departments.lookup', ['code' => $payload]);
        same([false, 'not_found', []], [$r['ok'], $r['error']['kind'], $r['meta']['selected']], "secure: $payload");
        same("/intranet/departments/department[@published='true']", $r['meta']['expression'], 'constant expression');
    }
});
