<?php

declare(strict_types=1);

// Intranet service test suite: a plain PHP runner (no Composer). Runs inside the image:
//   docker run --rm --network none --read-only --tmpfs /tmp nexacorp-xpath-injection-range/intranet:1.0 \
//       php /opt/intranet/tests/run.php
// Exit code 0 when every assertion holds. Each file in cases/ registers its tests with test().

require dirname(__DIR__) . '/src/autoload.php';
require __DIR__ . '/helpers.php';

use NexaCorp\Intranet\Parser;
use NexaCorp\Intranet\XPathQuote;

Parser::harden();
echo 'NexaCorp intranet service tests (PHP ' . PHP_VERSION . ', libxml2 ' . LIBXML_DOTTED_VERSION
    . ', DOMXPath::quote ' . (XPathQuote::available() ? 'available' : 'missing') . ')' . PHP_EOL;

foreach (['engine', 'literals', 'parser', 'department_lookup', 'document_search', 'expert_search', 'document_api',
          'api_rest', 'api_soap', 'api_graphql', 'api_hard_rest', 'api_hard_soap', 'api_hard_graphql', 'service', 'data'] as $case) {
    echo PHP_EOL . '[' . $case . ']' . PHP_EOL;
    require __DIR__ . '/cases/' . $case . '.php';
}

remove_tree(TMP);
echo PHP_EOL . sprintf('%d tests, %d assertions, %d failures', T::$tests, T::$assertions, count(T::$failures)) . PHP_EOL;
foreach (T::$failures as $failure) {
    echo '  - ' . $failure . PHP_EOL;
}
// Machine-readable line read by ./nexacorp test (tools/test_summary.py). This runner has no skip mechanism.
echo sprintf('RESULT: passed=%d failed=%d skipped=0', T::$tests - T::$failedTests, T::$failedTests) . PHP_EOL;
exit(T::$failures === [] ? 0 : 1);
