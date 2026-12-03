<?php

declare(strict_types=1);

namespace NexaCorp\Intranet;

use DOMDocument;
use DOMElement;

/**
 * SOAP 1.1 and 1.2 messages of the RecordsRegistry service (PLAN §13). The portal relays the raw envelope, the
 * SOAP version it read from the Content-Type and the action. Requests are read with the hardened Parser (no DTD,
 * no entities, no network) and navigated with DOM calls; responses and faults are built with DOMDocument, so no
 * value is ever written into XML as text.
 */
final class Soap
{
    public const ENVELOPE_NS = ['1.1' => 'http://schemas.xmlsoap.org/soap/envelope/',
                                '1.2' => 'http://www.w3.org/2003/05/soap-envelope'];
    public const CONTENT_TYPE = ['1.1' => 'text/xml; charset=utf-8', '1.2' => 'application/soap+xml; charset=utf-8'];

    private const XML_NS = 'http://www.w3.org/XML/1998/namespace';
    /** SOAP 1.1 fault code => SOAP 1.2 fault code, HTTP status in 1.2 (1.1 always answers 500). */
    private const CODES = ['Client' => ['Sender', 400], 'Server' => ['Receiver', 500],
                           'VersionMismatch' => ['VersionMismatch', 500]];

    private function __construct(
        public readonly string $version,
        public readonly ?DOMElement $header,
        public readonly DOMElement $operation,
    ) {
    }

    /** The SOAP version the portal declared ("1.1" when it is missing or unknown). @param array<string, string> $params */
    public static function version(array $params): string
    {
        $version = $params['soap_version'] ?? '1.1';
        return isset(self::ENVELOPE_NS[$version]) ? $version : '1.1';
    }

    /**
     * The request's operation element: the first element of soap:Body, which must be $operation in $namespace.
     *
     * @param array<string, string> $params envelope, soap_version, action
     */
    public static function read(array $params, string $namespace, string $operation): self|Result
    {
        $version = self::version($params);
        $envelopeNs = self::ENVELOPE_NS[$version];
        try {
            $document = Parser::parse($params['envelope'] ?? '');
        } catch (XmlRejected) {
            return self::fault($version, 'Client', 'The message could not be parsed.');
        }
        $root = $document->documentElement;
        if ($root->localName !== 'Envelope' || $root->namespaceURI !== $envelopeNs) {
            return self::fault($version, 'VersionMismatch', "The message is not a SOAP $version envelope.");
        }
        $header = null;
        $body = null;
        foreach ($root->childNodes as $child) {
            if (!$child instanceof DOMElement) {
                continue;
            }
            if ($child->namespaceURI === $envelopeNs && $child->localName === 'Header' && $header === null && $body === null) {
                $header = $child;
            } elseif ($child->namespaceURI === $envelopeNs && $child->localName === 'Body' && $body === null) {
                $body = $child;
            } else {
                return self::fault($version, 'Client', 'The envelope may hold one Header followed by one Body.');
            }
        }
        $first = $body === null ? null : self::firstElement($body);
        if ($first === null || $first->namespaceURI !== $namespace || $first->localName !== $operation) {
            return self::fault($version, 'Client', "The Body must hold a $operation element in $namespace.");
        }
        return new self($version, $header, $first);
    }

    /** The first child element of the operation named $name in the operation's namespace. */
    public function child(string $name, ?DOMElement $parent = null): ?DOMElement
    {
        foreach (($parent ?? $this->operation)->childNodes as $node) {
            if ($node instanceof DOMElement && $node->namespaceURI === $this->operation->namespaceURI
                && $node->localName === $name) {
                return $node;
            }
        }
        return null;
    }

    /** @return list<DOMElement> the child elements of $parent named $name in the operation's namespace */
    public function children(DOMElement $parent, string $name): array
    {
        $found = [];
        foreach ($parent->childNodes as $node) {
            if ($node instanceof DOMElement && $node->namespaceURI === $this->operation->namespaceURI
                && $node->localName === $name) {
                $found[] = $node;
            }
        }
        return $found;
    }

    /** The decoded text of a child element (entities, character references and CDATA resolved by the parser). */
    public function text(string $name): ?string
    {
        return $this->child($name)?->textContent;
    }

    /**
     * A response envelope whose Body holds <prefix:{Operation}Response> in $namespace; $fill adds its content
     * with add().
     *
     * @param callable(DOMElement): void $fill
     * @param list<string> $selected
     * @param array{type: string, object: string}|null $event
     */
    public function respond(string $prefix, callable $fill, array $selected, ?string $expression,
                            ?array $event = null): Result
    {
        $document = new DOMDocument('1.0', 'UTF-8');
        $body = self::body($document, $this->version);
        $response = $document->createElementNS((string) $this->operation->namespaceURI,
            $prefix . ':' . $this->operation->localName . 'Response');
        $body->appendChild($response);
        $fill($response);
        return Result::soap(200, self::CONTENT_TYPE[$this->version], (string) $document->saveXML(), $selected,
            $expression, null, $event);
    }

    /** Appends <prefix:name> (same namespace and prefix as $parent) with optional text and attributes. */
    public static function add(DOMElement $parent, string $name, ?string $text = null, array $attributes = []): DOMElement
    {
        $document = $parent->ownerDocument;
        $element = $document->createElementNS((string) $parent->namespaceURI, $parent->prefix . ':' . $name);
        foreach ($attributes as $attribute => $value) {
            $element->setAttribute((string) $attribute, (string) $value);
        }
        if ($text !== null) {
            $element->appendChild($document->createTextNode($text));
        }
        $parent->appendChild($element);
        return $element;
    }

    /**
     * A fault in the message's SOAP version. $code is the SOAP 1.1 name: Client, Server or VersionMismatch
     * (Sender, Receiver or VersionMismatch in SOAP 1.2).
     */
    public static function fault(string $version, string $code, string $reason, ?string $expression = null,
                                 string $errorKind = 'bad_request'): Result
    {
        $version = isset(self::ENVELOPE_NS[$version]) ? $version : '1.1';
        [$code12, $status12] = self::CODES[$code] ?? self::CODES['Server'];
        $document = new DOMDocument('1.0', 'UTF-8');
        $body = self::body($document, $version);
        $ns = self::ENVELOPE_NS[$version];
        $fault = $body->appendChild($document->createElementNS($ns, 'soap:Fault'));
        if ($version === '1.1') {
            $fault->appendChild($document->createElement('faultcode'))
                ->appendChild($document->createTextNode('soap:' . (isset(self::CODES[$code]) ? $code : 'Server')));
            $fault->appendChild($document->createElement('faultstring'))->appendChild($document->createTextNode($reason));
            $status = 500;
        } else {
            $value = $fault->appendChild($document->createElementNS($ns, 'soap:Code'))
                ->appendChild($document->createElementNS($ns, 'soap:Value'));
            $value->appendChild($document->createTextNode('soap:' . $code12));
            $text = $fault->appendChild($document->createElementNS($ns, 'soap:Reason'))
                ->appendChild($document->createElementNS($ns, 'soap:Text'));
            $text->setAttributeNS(self::XML_NS, 'xml:lang', 'en');
            $text->appendChild($document->createTextNode($reason));
            $status = $status12;
        }
        return Result::soap($status, self::CONTENT_TYPE[$version], (string) $document->saveXML(), [], $expression,
            $errorKind);
    }

    private static function body(DOMDocument $document, string $version): DOMElement
    {
        $ns = self::ENVELOPE_NS[$version];
        $envelope = $document->appendChild($document->createElementNS($ns, 'soap:Envelope'));
        $body = $document->createElementNS($ns, 'soap:Body');
        $envelope->appendChild($body);
        return $body;
    }

    private static function firstElement(DOMElement $parent): ?DOMElement
    {
        foreach ($parent->childNodes as $node) {
            if ($node instanceof DOMElement) {
                return $node;
            }
        }
        return null;
    }
}
