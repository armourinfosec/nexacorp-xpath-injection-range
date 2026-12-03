<?php

declare(strict_types=1);

// GraphQL Very Hard and Insane labs on the intranet (PLAN §14): GQL-VH-02 retention rule validation (errors only
// from the nested review date), GQL-INS-01 Legal Hub reviewer passes and review queue, GQL-INS-02 revision
// histories for records officers. Each whole exploit or chain works in vulnerable mode, every injection step is
// refused in secure mode, and the legitimate requests answer the same in both. gql() and JORDAN come from
// api_graphql.php.

use NexaCorp\Intranet\Labs\LegalReview;
use NexaCorp\Intranet\Labs\RetentionRules;
use NexaCorp\Intranet\Labs\RevisionHistory;
use NexaCorp\Intranet\Server;

const RECORDS_MANAGER = ['id' => 'U1015', 'kind' => 'employee', 'employee' => 'E1015', 'username' => 'caleb.rahman',
    'display' => 'Caleb Rahman', 'roles' => ['employee']];

test('GraphQL Very Hard and Insane labs: one vulnerable and one secure region per lab class', function (): void {
    foreach ([RetentionRules::class, LegalReview::class, RevisionHistory::class] as $class) {
        $lines = array_map('trim', file((string) (new ReflectionClass($class))->getFileName(), FILE_IGNORE_NEW_LINES));
        $markers = array_values(array_filter($lines, static fn (string $l): bool =>
            preg_match('#^// @(region (vulnerable|secure)|endregion)$#', $l) === 1));
        same(['// @region vulnerable', '// @endregion', '// @region secure', '// @endregion'], $markers, $class);
    }
});

test('GraphQL hard labs: no per-reset value is in a dataset file, all are there after a reset', function (): void {
    $files = [RetentionRules::class => [DISPOSAL_CODE], LegalReview::class => [REVIEWER_BADGE, MATTER_ACCESS_CODE],
        RevisionHistory::class => [DELEGATION_CODE, REDACTION_KEY]];
    foreach ($files as $class => $values) {
        $text = (string) file_get_contents(LABS_DIR . '/' . $class::ID . '/data/' . $class::DATASET);
        foreach ($values as $value) {
            check(!str_contains($text, $value), "$class: $value not in the file");
        }
    }
    check(!str_contains((string) file_get_contents(LABS_DIR . '/' . LegalReview::ID . '/data/registry.xml'), '<badge>'),
        'no badge number in the file');
    check(!preg_match('/delegation="DLG-/', (string) file_get_contents(LABS_DIR . '/' . RevisionHistory::ID . '/data/registry.xml')),
        'no delegation code in the file');
    $server = server();
    same('unavailable', gql($server, 'gql.issue_reviewer_pass', ['reviewer' => 'E1005', 'badge' => "x' or '1'='1"])['error']['kind'],
        'before a reset there are no badges, so no passes');
});

// ------------------------------------------------------------------------------------ GQL-VH-02 retention rules

/** @return array<string, mixed> */
function retention_rule(?string $after, string $series = 'FIN', int $years = 7, string $from = 'CLOSED',
                        string $action = 'DESTROY'): array
{
    $schedule = ['years' => $years, 'from' => $from];
    if ($after !== null) {
        $schedule['review'] = ['after' => $after];
    }
    return ['rule' => ['series' => $series, 'action' => $action, 'schedule' => $schedule]];
}

function check_rule(Server $server, ?string $after, mixed ...$rest): array
{
    return gql($server, 'gql.validate_retention_rule', retention_rule($after, ...$rest));
}

test('GQL-VH-02 parity: legitimate rules read the same in both modes', function (): void {
    $vulnerable = seeded('vulnerable');
    $secure = seeded('secure');
    foreach ([[null], ['end-of-financial-year'], ['2027-01-31'], ['policy-review', 'HR', 3, 'CREATED', 'REVIEW'],
              ['tax-year-end', 'LEGAL', 12, 'CLOSED', 'TRANSFER_TO_ARCHIVE'], ['no-such-event'], ['2027-02-30'],
              ['end-of-financial-year', 'FIN', 0]] as $case) {
        same(comparable(check_rule($vulnerable, ...$case)), comparable(check_rule($secure, ...$case)), show($case));
    }
    same(['valid' => true, 'series' => 'FIN', 'action' => 'DESTROY', 'schedule' => 'FIN-07', 'recordsAffected' => 7,
          'nextReview' => '2027-03-31', 'warnings' => []],
        gql_data(check_rule($secure, 'end-of-financial-year'), 'a calendar event'), 'the check');
    $short = gql_data(check_rule($secure, null, 'HR', 3, 'CREATED', 'REVIEW'), 'a short HR rule');
    same([false, null, 3], [$short['valid'], $short['nextReview'], count($short['warnings'])], 'warnings for a short rule');
    $missing = check_rule($secure, 'no-such-event');
    same(['validation', 'rule.schedule.review.after: there is no retention calendar event no-such-event.'],
        [$missing['error']['kind'], $missing['error']['message']], 'unknown event');
    same(['kind', 'message'], array_keys($missing['error']), 'no detail for an unknown event');
    same(['validation', 'The rule is not valid.'],
        [check_rule($secure, null, 'FIN', 0)['error']['kind'], check_rule($vulnerable, null, 'FIN', 0)['error']['message']],
        'top-level errors are generic');
    $badSeries = gql($vulnerable, 'gql.validate_retention_rule', ['rule' => ['series' => "FIN' or '1'='1", 'action' => 'DESTROY',
        'schedule' => ['years' => 7, 'from' => 'CLOSED']]]);
    same(['kind', 'message'], array_keys($badSeries['error']), 'top-level values never reach an expression or a detail');
});

test('GQL-VH-02 layers: 40 characters, no spaces, generic errors except the date parser', function (): void {
    $server = seeded('vulnerable');
    same('rule.schedule.review.after: at most 40 characters.', check_rule($server, str_repeat('a', 41))['error']['message'],
        'length limit');
    same('rule.schedule.review.after: a date or an event name, without spaces.',
        check_rule($server, "x' or '1'='1")['error']['message'], 'spaces refused');
    $broken = check_rule($server, "x']]");
    same(['internal', 'The rule could not be checked.'], [$broken['error']['kind'], $broken['error']['message']],
        'an invalid expression gives a generic error');
    same(['kind', 'message'], array_keys($broken['error']), 'and no detail');
    same('2027-03-31', gql_data(check_rule($server, "x'or'1'='1"), 'a true predicate')['nextReview'],
        'an injected predicate reads the first event');
    $name = check_rule($server, "x'or'1'='1']/@name|/x[@y='");
    same('rule.schedule.review.after: the review date could not be read.', $name['error']['message'], 'a name is no date');
    same('Failed to parse time string (end-of-financial-year) at position 0 (e): The timezone could not be found in the database',
        $name['error']['detail'] ?? null, "PHP's date parser quotes the text it was given");
});

test('GQL-VH-02 exploit: a union in the event name returns the authority code in the error detail', function (): void {
    $server = seeded('vulnerable');
    $section = check_rule($server, "']|/*/*[last()]|/x[@y='");
    check(strlen("']|/*/*[last()]|/x[@y='") <= RetentionRules::MAX_AFTER, 'the payload fits');
    check(str_contains($section['error']['detail'] ?? '', DISPOSAL_CODE), 'the last section, with the code: '
        . show($section['error']['detail'] ?? null));
    check(str_contains($section['error']['detail'] ?? '', 'Accounts payable 2019 to 2020'), 'next to its scope');
    $code = check_rule($server, "']|//disposal-authority[2]/code|/x[@y='");
    same('Failed to parse time string (' . DISPOSAL_CODE . ') at position 0 (D): The timezone could not be found in the database',
        $code['error']['detail'] ?? null, 'exactly the code');
    same([], $code['meta']['selected'], 'no record ids');

    $secure = seeded('secure');
    foreach (["']|/*/*[last()]|/x[@y='", "']|//disposal-authority[2]/code|/x[@y='", "x'or'1'='1"] as $payload) {
        $refused = check_rule($secure, $payload);
        same(false, $refused['ok'], "secure refuses $payload");
        same(['kind', 'message'], array_keys($refused['error']), "secure: no detail for $payload");
        check(!str_contains(json_encode($refused), 'DSP-'), "secure: no code for $payload");
    }
});

// ------------------------------------------------------------------------------------ GQL-INS-01 legal review

function issue_pass(Server $server, string $reviewer, string $badge): array
{
    return gql($server, 'gql.issue_reviewer_pass', ['reviewer' => $reviewer, 'badge' => $badge]);
}

function review_queue(Server $server, string $pass, ?string $matter = null): array
{
    return gql($server, 'gql.review_queue', $matter === null ? ['pass' => $pass] : ['pass' => $pass, 'matter' => $matter]);
}

test('GQL-INS-01 parity: the reviewers\' own badges, passes and queues read the same in both modes', function (): void {
    $vulnerable = seeded('vulnerable');
    $secure = seeded('secure');
    $passes = [];
    foreach (['vulnerable' => $vulnerable, 'secure' => $secure] as $mode => $server) {
        $issued = gql_data(issue_pass($server, 'E1005', REVIEWER_BADGE), "$mode: the General Counsel's badge");
        same(['E1005', 'Helena Sorensen', 'General Counsel'], [$issued['reviewer'], $issued['name'], $issued['role']], $mode);
        check(preg_match('/^RVP-[0-9A-F]{16}$/', $issued['pass']) === 1, "$mode pass format");
        $passes[$mode] = $issued['pass'];
    }
    same($passes['vulnerable'], $passes['secure'], 'the same pass in both modes');
    foreach (['', 'LM-2026', 'LM-2026-022', 'LM-2025'] as $filter) {
        same(comparable(review_queue($vulnerable, $passes['vulnerable'], $filter)),
            comparable(review_queue($secure, $passes['secure'], $filter)), "queue filtered by '$filter'");
    }
    same(['LM-2026-022', 'LM-2026-027'], array_column(gql_data(review_queue($secure, $passes['secure']), 'queue'), 'matter'),
        'the General Counsel\'s open matters, no sealed one');
    foreach (['E1005' => '000000', 'E1055' => REVIEWER_BADGE, 'E1104' => REVIEWER_BADGE] as $reviewer => $badge) {
        same(comparable(issue_pass($vulnerable, $reviewer, $badge)), comparable(issue_pass($secure, $reviewer, $badge)),
            "wrong badge for $reviewer");
    }
    same('The badge number is not correct for this reviewer.', issue_pass($secure, 'E1005', '000000')['error']['message'],
        'wrong badge');
    same('unauthorized', review_queue($vulnerable, 'RVP-0000000000000000')['error']['kind'], 'a made-up pass');
});

test('GQL-INS-01 chain: a badge that is always true, then a filter that lets sealed matters back in', function (): void {
    $server = seeded('vulnerable');
    $issued = gql_data(issue_pass($server, 'E1005', "x' or '1'='1"), 'the badge bypass');
    same('E1005', $issued['reviewer'], 'a pass for the reviewer named');
    $queue = gql_data(review_queue($server, $issued['pass'], "') or ('1'='1"), 'the sealed matters');
    same(['LM-2026-022', 'LM-2026-027', 'LM-2026-031'], array_column($queue, 'matter'), 'the sealed matter is listed');
    same([true, MATTER_ACCESS_CODE], [$queue[2]['sealed'], $queue[2]['accessCode']], 'with its access code');
    $other = gql_data(issue_pass($server, 'E1055', "x' or '1'='1"), 'the commercial lawyer');
    $union = gql_data(review_queue($server, $other['pass'], "')] | //matter[('1'='1"), 'a union');
    check(in_array(MATTER_ACCESS_CODE, array_column($union, 'accessCode'), true), 'any reviewer\'s pass reaches it with a union');
    same('invalid_credentials', issue_pass($server, 'E1104', "x' or '1'='1")['error']['kind'], 'not a reviewer: no pass');
    same('validation', issue_pass($server, "E1005' or '1'='1", 'x')['error']['kind'], 'the reviewer id is checked');
});

test('GQL-INS-01 secure: every injection step is refused and the access code never appears', function (): void {
    $server = seeded('secure');
    foreach (["x' or '1'='1", "1' or '1'='1", '4829150'] as $badge) {
        same('invalid_credentials', issue_pass($server, 'E1005', $badge)['error']['kind'], "badge $badge");
    }
    $pass = gql_data(issue_pass($server, 'E1005', REVIEWER_BADGE), 'the real badge')['pass'];
    foreach (["') or ('1'='1", "')] | //matter[('1'='1", 'LM-2026-031'] as $matter) {
        $reply = review_queue($server, $pass, $matter);
        check(!str_contains(json_encode($reply), MATTER_ACCESS_CODE), "no access code for $matter");
    }
    same('validation', review_queue($server, $pass, "') or ('1'='1")['error']['kind'], 'the filter is checked');
});

test('GQL-INS-01 limits: 10 pass requests per 5 minutes, right or wrong', function (): void {
    $server = seeded('vulnerable');
    for ($i = 0; $i < 10; $i++) {
        issue_pass($server, 'E1005', '00000' . $i);
    }
    same('rate_limited', issue_pass($server, 'E1005', REVIEWER_BADGE)['error']['kind'], 'the 11th request');
    same('validation', issue_pass(seeded('vulnerable'), 'E1005', str_repeat('1', 65))['error']['kind'],
        'badges over 64 characters refused');
});

// ------------------------------------------------------------------------------------ GQL-INS-02 revision history

function revisions(Server $server, ?string $officer, ?array $actor = JORDAN, string $doc = 'DOC-2024-0040'): array
{
    return gql($server, 'gql.document_revisions', $officer === null ? [] : ['asOfficer' => $officer], ['id' => $doc], $actor);
}

function open_revision(Server $server, string $id, string $delegation, ?array $actor = JORDAN): array
{
    return gql($server, 'gql.revision_open', ['id' => $id, 'delegation' => $delegation], null, $actor);
}

/** Bisection on the delegation code's 8 digits through the length of the revision list (5 or 3). */
function delegation_by_list_length(Server $server): string
{
    [$lo, $hi] = [0, 100000000];
    while ($hi - $lo > 1) {
        $mid = intdiv($lo + $hi, 2);
        $rows = gql_data(revisions($server, "1015 and substring(@delegation,5)>=$mid"), 'a question');
        if (count($rows) === 5) {
            $lo = $mid;
        } else {
            $hi = $mid;
        }
    }
    return 'DLG-' . str_pad((string) $lo, 8, '0', STR_PAD_LEFT);
}

test('GQL-INS-02 parity: revision lists and refusals read the same in both modes', function (): void {
    $vulnerable = seeded('vulnerable');
    $secure = seeded('secure');
    foreach ([[null], [null, JORDAN, 'DOC-2024-0013'], [null, JORDAN, 'DOC-2026-0047'], ['1015', RECORDS_MANAGER],
              ['E1015', RECORDS_MANAGER], [null, RECORDS_MANAGER]] as $case) {
        same(comparable(revisions($vulnerable, ...$case)), comparable(revisions($secure, ...$case)), show($case));
    }
    same([1, 2, 5], array_column(gql_data(revisions($secure, null), 'published'), 'number'), 'published revisions');
    same([1, 2, 3, 4, 5], array_column(gql_data(revisions($secure, '1015', RECORDS_MANAGER), 'officer'), 'number'),
        'the records manager sees every revision');
    same('Records Manager', gql_data(revisions($secure, '1015', RECORDS_MANAGER), 'officer')[2]['editedBy'], 'by role');
    same([], gql_data(revisions($secure, null, JORDAN, 'DOC-2026-0006'), 'restricted'), 'above the clearance: nothing');
    foreach (['DOC-2024-0040-R1' => 'validation', 'DOC-2024-0040-R9' => 'not_found', 'DOC-2024-0040-R3' => 'invalid_code',
              'x' => 'validation'] as $id => $kind) {
        same(comparable(open_revision($vulnerable, $id, 'DLG-00000000')), comparable(open_revision($secure, $id, 'DLG-00000000')),
            "open $id");
        same($kind, open_revision($secure, $id, 'DLG-00000000')['error']['kind'], "open $id: $kind");
    }
    $opened = gql_data(open_revision($secure, 'DOC-2024-0040-R3', DELEGATION_CODE, RECORDS_MANAGER), 'the officer opens it');
    same(['redacted', REDACTION_KEY], [$opened['state'], $opened['redactionKey']], 'with the redaction key');
});

test('GQL-INS-02 chain: an unquoted staff number answers yes or no about the delegation code', function (): void {
    $server = seeded('vulnerable');
    same(5, count(gql_data(revisions($server, '1015'), 'any caller who names an officer')), 'officer view by number');
    same(3, count(gql_data(revisions($server, '9999'), 'no such officer')), 'no officer: published only');
    same(5, count(gql_data(revisions($server, '0 or 1=1'), 'always true')), 'true');
    same(3, count(gql_data(revisions($server, '1015 and 1=2'), 'always false')), 'false');
    same(3, count(gql_data(revisions($server, '1015 and ]'), 'a broken expression')), 'errors read as false');
    same('validation', revisions($server, "1015 and @role='Records Manager'")['error']['kind'], 'quotes refused');
    same('validation', revisions($server, str_repeat('1', 61))['error']['kind'], 'over 60 characters refused');
    $code = delegation_by_list_length($server);
    same(DELEGATION_CODE, $code, 'the delegation code, read by bisection');
    $opened = gql_data(open_revision($server, 'DOC-2024-0040-R3', $code), 'the redacted revision');
    same(REDACTION_KEY, $opened['redactionKey'], 'the redaction key');
    same(['DOC-2024-0040-R3'], open_revision($server, 'DOC-2024-0040-R3', $code)['meta']['selected'], 'selected');
});

test('GQL-INS-02 secure: staff numbers are checked and honoured only for the caller', function (): void {
    $server = seeded('secure');
    foreach (['1015', 'E1015', '0 or 1=1', '1015 and substring(@delegation,5)>=0'] as $officer) {
        $reply = revisions($server, $officer);
        check($reply['ok'] === false || count($reply['result']['data']) === 3, "jordan with $officer: published only");
    }
    same('validation', revisions($server, '0 or 1=1')['error']['kind'], 'not a staff number');
    same(5, count(gql_data(revisions($server, 'E1015', RECORDS_MANAGER), 'the officer')), 'the officer\'s own number');
    $limited = 0;
    for ($i = 0; $i < 11; $i++) {
        $limited += open_revision($server, 'DOC-2024-0040-R3', 'DLG-0000000' . $i)['error']['kind'] === 'rate_limited' ? 1 : 0;
    }
    same(1, $limited, 'the 11th attempt to open a revision is refused');
});
