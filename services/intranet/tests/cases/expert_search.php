<?php

declare(strict_types=1);

// XP-02 · Document expert search (documents.expert_search) and the archive unlock form (archives.unlock).

use NexaCorp\Intranet\XPathQuote;

function axes_filter(string $condition): string
{
    return "type='policy' and following::archive[@id='LH-2026-03' and $condition]";
}

test('XP-02 parity: legitimate expert filters give identical results in both modes', function (): void {
    $vulnerable = seeded('vulnerable');
    $secure = seeded('secure');
    $filters = ["type='policy' and version >= 2", "type = 'policy'", "contains(title,'Policy') or type='guide'",
        "not(type='policy') and status='draft'", "(type='report' or type='minutes') and version > 3",
        'starts-with(title, "Data")', "department = 'LEGAL'", 'version = 3', "owner='Nina Patel'",
        "keywords != 'x' and version <= 1", "contains(keywords, \"o'brien\")", "type='board-pack'",
        "updated = '2026-11-12' or version < 2.5", "type='policy' and version>=2"];
    foreach ($filters as $filter) {
        foreach (['internal', 'restricted'] as $clearance) {
            $v = op($vulnerable, 'documents.expert_search', ['filter' => $filter, 'clearance' => $clearance]);
            $s = op($secure, 'documents.expert_search', ['filter' => $filter, 'clearance' => $clearance]);
            same(true, $s['ok'], "secure accepts $filter");
            same(comparable($v), comparable($s), "$filter as $clearance");
            foreach ($s['result']['documents'] ?? [] as $document) {
                check($document['classification'] !== 'restricted', "$filter never lists restricted documents");
            }
        }
    }
    $example = op($secure, 'documents.expert_search', ['filter' => "type='policy' and version >= 2", 'clearance' => 'internal']);
    check(count(ids($example)) > 2, 'the documented example lists policies');
    foreach ($example['result']['documents'] as $document) {
        check($document['type'] === 'policy' && $document['version'] >= 2, $document['id'] . ' matches the filter');
    }
    same([], ids(op($secure, 'documents.expert_search', ['filter' => "type='board-pack'", 'clearance' => 'restricted'])),
        'restricted board packs never appear in expert search');
});

test('XP-02 exploit: following:: past the denylist leaks the passphrase in vulnerable mode', function (): void {
    $server = seeded('vulnerable');
    $hit = op($server, 'documents.expert_search', ['filter' => axes_filter("starts-with(@passphrase,'k')"), 'clearance' => 'internal']);
    $miss = op($server, 'documents.expert_search', ['filter' => axes_filter("starts-with(@passphrase,'a')"), 'clearance' => 'internal']);
    check(count(ids($hit)) > 0, 'right first character lists the policies');
    same([], ids($miss), 'wrong first character lists nothing');
    same(ids(op($server, 'documents.expert_search', ['filter' => "type='policy'", 'clearance' => 'internal'])), ids($hit),
        'exactly the policy list');

    $extracted = '';
    for ($n = 1; $n <= 8; $n++) {
        [$low, $high] = [0, 32];
        while ($high - $low > 1) {
            $mid = intdiv($low + $high, 2);
            $condition = "string-length(substring-before('" . PASS_ALPHABET . "',substring(@passphrase,$n,1))) < $mid";
            $listed = ids(op($server, 'documents.expert_search', ['filter' => axes_filter($condition), 'clearance' => 'internal']));
            [$low, $high] = $listed !== [] ? [$low, $mid] : [$mid, $high];
        }
        $extracted .= PASS_ALPHABET[$low];
    }
    same(PASSPHRASE, $extracted, 'passphrase extracted');
    $unlocked = op($server, 'archives.unlock', ['id' => 'LH-2026-03', 'passphrase' => $extracted]);
    same(true, $unlocked['ok'], 'the extracted passphrase unlocks the archive');

    foreach (["type='policy' and /registry", "type='x' | //archive", "document('x')", "doc ('x')", 'count(//*)'] as $blocked) {
        $r = op($server, 'documents.expert_search', ['filter' => $blocked, 'clearance' => 'internal']);
        same([false, 'validation', "Expert filters can't contain '/', '|' or document functions."],
            [$r['ok'], $r['error']['kind'], $r['error']['message']], "denylist: $blocked");
    }
    $broken = op($server, 'documents.expert_search', ['filter' => "type='", 'clearance' => 'internal']);
    same([false, 'validation', "Your filter couldn't be understood."],
        [$broken['ok'], $broken['error']['kind'], $broken['error']['message']], 'broken filter');
});

test('XP-02 exploit fails in secure mode (parsed, allowlisted filters)', function (): void {
    $server = seeded('secure');
    $refused = [axes_filter("starts-with(@passphrase,'k')"), "type='policy' and ('a'='a')", "type='x' or 1=1",
        "type='policy'] | //*[x='", "@classification='restricted'", "type='policy' and position()=1", "title = 'a' or",
        "contains(@passphrase,'k')", "type=='x'", "TYPE='policy'", "type='policy' and following::archive",
        str_repeat('(', 12) . "type='policy'" . str_repeat(')', 12), "type='policy' and version >= -1", 'type',
        "contains(title, 2)", "type='policy' and"];
    foreach ($refused as $filter) {
        $r = op($server, 'documents.expert_search', ['filter' => $filter, 'clearance' => 'internal']);
        same([false, 'validation', "Your filter couldn't be understood.", []],
            [$r['ok'], $r['error']['kind'] ?? null, $r['error']['message'] ?? null, $r['meta']['selected']],
            "secure refuses $filter");
    }
    $quoted = op($server, 'documents.expert_search', ['filter' => "title = \"Bob's\" or title = 'a\"b'", 'clearance' => 'internal']);
    same(true, $quoted['ok'], 'string values with quotes are accepted');
    same("/registry/document[@classification!='restricted'][title = " . XPathQuote::literal("Bob's") . ' or title = '
        . XPathQuote::literal('a"b') . ']', $quoted['meta']['expression'], 'built from fixed fragments and quote() literals');
    $nested = op($server, 'documents.expert_search', ['filter' => str_repeat('(', 5) . "type='policy'" . str_repeat(')', 5),
        'clearance' => 'internal']);
    same(true, $nested['ok'], 'moderate nesting is fine');
    same('validation', op($server, 'documents.expert_search', ['filter' => '  ', 'clearance' => 'internal'])['error']['kind'],
        'empty filter');
});

test('XP-02 archive unlock: right and wrong passphrases', function (): void {
    foreach (['vulnerable', 'secure'] as $mode) {
        $server = seeded($mode);
        $wrong = op($server, 'archives.unlock', ['id' => 'LH-2026-03', 'passphrase' => 'aaaaaaaa']);
        same([false, 'invalid_code', "That passphrase isn't valid."],
            [$wrong['ok'], $wrong['error']['kind'], $wrong['error']['message']], "wrong passphrase ($mode)");
        $right = op($server, 'archives.unlock', ['id' => 'LH-2026-03', 'passphrase' => PASSPHRASE]);
        same(true, $right['ok'], "right passphrase ($mode)");
        same(['type' => 'archive.unlocked', 'object' => 'LH-2026-03'], $right['meta']['event'], 'event');
        same(['LH-2026-03'], $right['meta']['selected'], 'selected');
        same(['id', 'matter', 'custodian', 'created', 'items'], array_keys($right['result']['archive']), 'archive fields');
        same(4, count($right['result']['archive']['items']), 'archive items');
        same(['doc', 'title'], array_keys($right['result']['archive']['items'][0]), 'item fields');
        same('invalid_code', op($server, 'archives.unlock', ['id' => 'LH-2025-02', 'passphrase' => ''])['error']['kind'],
            'an archive without a passphrase never opens');
        same('not_found', op($server, 'archives.unlock', ['id' => 'LH-1999-01', 'passphrase' => 'x'])['error']['kind'],
            'unknown archive');
    }
});
