<?php

declare(strict_types=1);

namespace NexaCorp\Intranet;

use DOMDocument;
use RuntimeException;

/**
 * The only way this service turns bytes into a DOM: datasets, journals and request bodies alike, in every mode.
 *
 *  - loadXML($xml, LIBXML_NONET) only. Never LIBXML_NOENT, LIBXML_DTDLOAD, LIBXML_DTDATTR, LIBXML_DTDVALID,
 *    LIBXML_XINCLUDE or LIBXML_PARSEHUGE (libxml2's default depth and text limits stay on).
 *  - Any DOCTYPE or ENTITY declaration is refused before parsing, and again if the parsed tree has a doctype.
 *  - Only UTF-8 is accepted, so the textual checks above cannot be dodged with another encoding.
 *  - External loads are impossible: the external entity loader always answers null.
 *  - XInclude elements are refused (xinclude() is never called either).
 */
final class Parser
{
    public const MAX_BODY_BYTES = 65536;
    public const MAX_DOCUMENT_BYTES = 4194304;

    public const REJECT_TOO_LARGE = 'too_large';
    public const REJECT_DOCTYPE = 'doctype';
    public const REJECT_ENCODING = 'encoding';
    public const REJECT_MALFORMED = 'malformed';
    public const REJECT_XINCLUDE = 'xinclude';

    private const XINCLUDE_NAMESPACES = ['http://www.w3.org/2001/XInclude', 'http://www.w3.org/2003/XInclude'];

    public static function harden(): void
    {
        libxml_use_internal_errors(true);
        libxml_set_external_entity_loader(static fn (): mixed => null);
    }

    /** @return array<string, mixed> reported by /v1/control/info */
    public static function settings(): array
    {
        return [
            'resolve_entities' => false,
            'load_dtd' => false,
            'network' => false,
            'doctype' => 'rejected',
            'xinclude' => 'rejected',
            'external_entity_loader' => 'blocked',
            'options' => 'LIBXML_NONET',
            'max_body_bytes' => self::MAX_BODY_BYTES,
            'max_document_bytes' => self::MAX_DOCUMENT_BYTES,
            'extension_functions' => 'none',
        ];
    }

    public static function parse(string $xml, int $maxBytes = self::MAX_BODY_BYTES): DOMDocument
    {
        self::harden();
        if (strlen($xml) > $maxBytes) {
            throw new XmlRejected(self::REJECT_TOO_LARGE, 'The document is too large.');
        }
        if (stripos($xml, '<!DOCTYPE') !== false || stripos($xml, '<!ENTITY') !== false) {
            throw new XmlRejected(self::REJECT_DOCTYPE, 'Document type declarations are not allowed.');
        }
        if (!mb_check_encoding($xml, 'UTF-8') || str_contains($xml, "\0")) {
            throw new XmlRejected(self::REJECT_ENCODING, 'The document must be UTF-8.');
        }
        $declaration = '/^(?:\xEF\xBB\xBF)?<\?xml\s[^>]*?\bencoding\s*=\s*["\']([^"\']*)["\']/';
        if (preg_match($declaration, $xml, $match) === 1 && strcasecmp($match[1], 'UTF-8') !== 0) {
            throw new XmlRejected(self::REJECT_ENCODING, 'The document must be UTF-8.');
        }
        if (trim($xml) === '') {
            throw new XmlRejected(self::REJECT_MALFORMED, 'The document is empty.');
        }

        libxml_clear_errors();
        $document = new DOMDocument();
        $loaded = $document->loadXML($xml, LIBXML_NONET);
        libxml_clear_errors();
        if ($loaded !== true || $document->documentElement === null) {
            throw new XmlRejected(self::REJECT_MALFORMED, 'The document is not well-formed XML.');
        }
        if ($document->doctype !== null) {
            throw new XmlRejected(self::REJECT_DOCTYPE, 'Document type declarations are not allowed.');
        }
        foreach (self::XINCLUDE_NAMESPACES as $namespace) {
            if ($document->getElementsByTagNameNS($namespace, '*')->length > 0) {
                throw new XmlRejected(self::REJECT_XINCLUDE, 'XInclude is not supported.');
            }
        }
        return $document;
    }

    /** Datasets and journals: files from the image or the service volume, never a path derived from input. */
    public static function parseFile(string $path): DOMDocument
    {
        $size = @filesize($path);
        if ($size === false) {
            throw new RuntimeException('Missing XML file: ' . $path);
        }
        if ($size > self::MAX_DOCUMENT_BYTES) {
            throw new XmlRejected(self::REJECT_TOO_LARGE, 'The document is too large.');
        }
        $xml = file_get_contents($path);
        if ($xml === false) {
            throw new RuntimeException('Unreadable XML file: ' . $path);
        }
        return self::parse($xml, self::MAX_DOCUMENT_BYTES);
    }
}
