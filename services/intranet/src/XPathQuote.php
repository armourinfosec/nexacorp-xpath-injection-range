<?php

declare(strict_types=1);

namespace NexaCorp\Intranet;

use DOMXPath;

/**
 * XPath 1.0 string literals. DOMXPath has no variable binding, so a value can only enter an expression as a
 * literal. PHP 8.4 added DOMXPath::quote(), which builds one; xpath_literal() is the equivalent fallback.
 */
final class XPathQuote
{
    public static function available(): bool
    {
        return method_exists(DOMXPath::class, 'quote');
    }

    /** A literal for $value: DOMXPath::quote() when the runtime has it, xpath_literal() otherwise. */
    public static function literal(string $value): string
    {
        return self::available() ? DOMXPath::quote($value) : xpath_literal($value);
    }
}

/**
 * XPath 1.0 has no escape sequence inside a literal, so:
 *   no single quote          → 'value'
 *   single but no double     → "value"
 *   both kinds               → concat('a',"'",'b"c')   (each single quote becomes its own "'" argument)
 */
function xpath_literal(string $value): string
{
    if (!str_contains($value, "'")) {
        return "'" . $value . "'";
    }
    if (!str_contains($value, '"')) {
        return '"' . $value . '"';
    }
    $parts = [];
    foreach (explode("'", $value) as $index => $chunk) {
        if ($index > 0) {
            $parts[] = '"\'"';
        }
        if ($chunk !== '') {
            $parts[] = "'" . $chunk . "'";
        }
    }
    // A value holding both kinds yields at least two arguments, as concat() requires.
    return 'concat(' . implode(',', $parts) . ')';
}
