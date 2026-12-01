<?php

declare(strict_types=1);

// XPath literals: DOMXPath::quote() and the xpath_literal() fallback.

use NexaCorp\Intranet\XPathQuote;

use function NexaCorp\Intranet\xpath_literal;

test('quote: DOMXPath::quote() and xpath_literal() round-trip through the engine', function (): void {
    $values = ['', 'abc', "a'b", 'a"b', "a'b\"c", "'\"", "''", '""', "x'y'z\"w\"", "'", '"', "é'ü\"ß", " ' \" ",
        "policy') and ('a'='a", 'x"] | //*["', "concat('a', \"b\")"];
    $document = new DOMDocument();
    $document->loadXML('<r/>');
    $xpath = new DOMXPath($document);
    foreach ($values as $value) {
        $document->documentElement->setAttribute('v', $value);
        foreach (['quote' => XPathQuote::literal($value), 'xpath_literal' => xpath_literal($value)] as $how => $literal) {
            same($value, $xpath->evaluate('string(' . $literal . ')'), "$how(" . show($value) . ') = ' . $literal);
            same(1.0, $xpath->evaluate('count(/r[@v = ' . $literal . '])'), "$how(" . show($value) . ') as a comparison');
        }
    }
});

test('quote: xpath_literal() shapes', function (): void {
    same("'abc'", xpath_literal('abc'), 'plain');
    same("''", xpath_literal(''), 'empty');
    same("\"a'b\"", xpath_literal("a'b"), 'single quote only');
    same("'a\"b'", xpath_literal('a"b'), 'double quote only');
    same("concat('a',\"'\",'b\"c')", xpath_literal("a'b\"c"), 'both kinds');
    same("concat(\"'\",'\"')", xpath_literal("'\""), 'just the two quotes');
    same(DOMXPath::quote("a'b\"c"), XPathQuote::literal("a'b\"c"), 'literal() uses DOMXPath::quote() when present');
});
