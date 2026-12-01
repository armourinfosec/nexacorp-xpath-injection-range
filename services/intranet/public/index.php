<?php

declare(strict_types=1);

// Front controller: Apache sends every request here (FallbackResource). Routing lives in Server::handle().

require dirname(__DIR__) . '/src/autoload.php';

use NexaCorp\Intranet\Server;

$headers = [];
foreach (getallheaders() as $name => $value) {
    $headers[strtolower((string) $name)] = (string) $value;
}
$path = parse_url((string) ($_SERVER['REQUEST_URI'] ?? '/'), PHP_URL_PATH);

if ((int) ($_SERVER['CONTENT_LENGTH'] ?? 0) > Server::MAX_BODY_BYTES) {
    // PHP has already dropped the body (post_max_size): refuse it rather than run the request without one.
    [$status, $payload] = Server::tooLarge();
} else {
    // Read one byte past the limit so a chunked oversized body is refused rather than truncated.
    $body = (string) file_get_contents('php://input', false, null, 0, Server::MAX_BODY_BYTES + 1);
    [$status, $payload] = Server::fromEnvironment()->handle(
        (string) ($_SERVER['REQUEST_METHOD'] ?? 'GET'),
        is_string($path) ? $path : '',
        $headers,
        $body,
    );
}

http_response_code($status);
header('Content-Type: application/json; charset=utf-8');
header('Cache-Control: no-store');
header('X-Content-Type-Options: nosniff');
echo Server::encode($payload);
