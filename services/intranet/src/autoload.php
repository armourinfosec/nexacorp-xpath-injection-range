<?php

declare(strict_types=1);

// Class loader for the intranet service (no Composer): NexaCorp\Intranet\Foo\Bar → src/Foo/Bar.php.
spl_autoload_register(static function (string $class): void {
    $prefix = 'NexaCorp\\Intranet\\';
    if (!str_starts_with($class, $prefix)) {
        return;
    }
    $relative = substr($class, strlen($prefix));
    if (preg_match('/^[A-Za-z][A-Za-z0-9]*(\\\\[A-Za-z][A-Za-z0-9]*)*$/', $relative) !== 1) {
        return;
    }
    $file = __DIR__ . '/' . str_replace('\\', '/', $relative) . '.php';
    if (is_file($file)) {
        require $file;
    }
});

// XPathQuote.php also defines the xpath_literal() function, which the class loader cannot load on demand.
require_once __DIR__ . '/XPathQuote.php';
