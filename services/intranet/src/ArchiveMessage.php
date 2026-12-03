<?php

declare(strict_types=1);

namespace NexaCorp\Intranet;

use DOMElement;

/**
 * Messages of the Records Centre's RecordsArchive SOAP service (PLAN §14). Its interface dates from the 2012
 * records system and is RPC/encoded: each part is an accessor element under the operation element (unqualified,
 * or in the service namespace) and may state its SOAP-encoding type with xsi:type. Values typed
 * xsd:base64Binary are decoded here, after the envelope has been parsed; xsd:token values are collapsed and
 * xsd:int values checked. A part without xsi:type is read as text.
 */
final class ArchiveMessage
{
    public const NS = 'urn:nexacorp:records-centre:2012';
    public const PREFIX = 'arc';

    private const XSI = 'http://www.w3.org/2001/XMLSchema-instance';
    private const XSD = 'http://www.w3.org/2001/XMLSchema';
    private const TYPES = ['string', 'token', 'int', 'base64Binary'];

    /** @param array<string, string> $params envelope, soap_version, action */
    public static function read(array $params, string $operation): Soap|Result
    {
        return Soap::read($params, self::NS, $operation);
    }

    /** The accessor element of a part: a child of the operation element, unqualified or in the service namespace. */
    public static function part(Soap $request, string $name): ?DOMElement
    {
        foreach ($request->operation->childNodes as $node) {
            if ($node instanceof DOMElement && $node->localName === $name
                && ($node->namespaceURI === null || $node->namespaceURI === self::NS)) {
                return $node;
            }
        }
        return null;
    }

    /** A part's value, decoded according to its xsi:type, at most $max characters; or a Client fault. */
    public static function value(Soap $request, string $name, int $max): string|Result
    {
        $part = self::part($request, $name);
        if ($part === null) {
            return self::invalid($request, "$name is required.");
        }
        $type = self::type($part);
        if ($type === null) {
            return self::invalid($request,
                "$name: xsi:type must be xsd:string, xsd:token, xsd:int or xsd:base64Binary.");
        }
        $value = $part->textContent;
        if ($type === 'base64Binary') {
            $value = base64_decode((string) preg_replace('/\s+/', '', $value), true);
            if ($value === false) {
                return self::invalid($request, "$name is not valid xsd:base64Binary.");
            }
            if (!mb_check_encoding($value, 'UTF-8')) {
                return self::invalid($request, "$name must be UTF-8 text.");
            }
        } elseif ($type === 'token') {
            $value = trim((string) preg_replace('/\s+/', ' ', $value));
        } elseif ($type === 'int') {
            $value = trim($value);
            if (preg_match('/^[+-]?\d{1,10}$/', $value) !== 1) {
                return self::invalid($request, "$name is not a valid xsd:int.");
            }
        }
        if (preg_match('/[\x00-\x08\x0B\x0C\x0E-\x1F\x7F]/', $value) === 1) {
            return self::invalid($request, "$name contains characters that are not allowed.");
        }
        if (mb_strlen($value) > $max) {
            return self::invalid($request, "$name: at most $max characters.");
        }
        return $value;
    }

    /** The XML Schema type named by xsi:type ("string" when there is none), or null for any other type. */
    private static function type(DOMElement $part): ?string
    {
        $qname = trim($part->getAttributeNS(self::XSI, 'type'));
        if ($qname === '') {
            return 'string';
        }
        [$prefix, $local] = str_contains($qname, ':') ? explode(':', $qname, 2) : [null, $qname];
        $namespace = $part->lookupNamespaceURI($prefix);
        return $namespace === self::XSD && in_array($local, self::TYPES, true) ? $local : null;
    }

    private static function invalid(Soap $request, string $reason): Result
    {
        return Soap::fault($request->version, 'Client', $reason, null, 'validation');
    }
}
