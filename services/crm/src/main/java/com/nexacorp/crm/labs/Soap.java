package com.nexacorp.crm.labs;

import com.nexacorp.crm.Call;
import com.nexacorp.crm.XmlParser;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.Set;
import javax.xml.parsers.DocumentBuilderFactory;
import javax.xml.parsers.ParserConfigurationException;
import org.w3c.dom.Document;
import org.w3c.dom.Element;
import org.w3c.dom.Node;

/**
 * Shared SOAP handling of the crm services PartnerBilling and CustomerAccounts (PLAN §13). The portal relays the raw
 * envelope, the SOAP version (from the content type) and the action; this class parses the envelope with the
 * service's hardened parser (no DOCTYPE, no entities, nothing external), checks the version, finds the operation
 * element, and builds responses and SOAP 1.1 / 1.2 faults through the DOM. Values are never concatenated into
 * XML text.
 */
public final class Soap {
    public static final String SOAP11 = "http://schemas.xmlsoap.org/soap/envelope/";
    public static final String SOAP12 = "http://www.w3.org/2003/05/soap-envelope";
    public static final String WSSE = "http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-wssecurity-secext-1.0.xsd";
    public static final String PASSWORD_TEXT =
            "http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-username-token-profile-1.0#PasswordText";
    public static final int MAX_ENVELOPE = 64 * 1024;
    static final String UNPARSABLE = "The message could not be parsed.";

    private Soap() {
    }

    /** A parsed request: the version the portal saw, the Header (or null) and the operation element. */
    public record Request(String version, Element header, Element operation) {
        public String envelopeNs() {
            return "1.2".equals(version) ? SOAP12 : SOAP11;
        }
    }

    /** Writes the content of a response operation element or of a fault detail. */
    public interface Writer {
        void write(Element parent);
    }

    /** A SOAP fault raised anywhere in a handler; turned into a fault envelope by {@link #handle}. */
    public static final class Fault extends RuntimeException {
        private static final long serialVersionUID = 1L;
        final String code;           // Client, Server or VersionMismatch (SOAP 1.1 names)
        final transient Writer detail;
        final String errorKind;

        public Fault(String code, String reason, Writer detail, String errorKind) {
            super(reason);
            this.code = code;
            this.detail = detail;
            this.errorKind = errorKind;
        }

        public static Fault client(String reason) {
            return new Fault("Client", reason, null, "bad_request");
        }

        public static Fault server(String reason, Writer detail) {
            return new Fault("Server", reason, detail, "internal");
        }
    }

    public interface Handler {
        Map<String, Object> run(Call c, Request rq) throws Exception;
    }

    /** Parses the envelope, checks that its operation element is `operation` in one of `namespaces`, runs the
     * handler, and turns any {@link Fault} into a fault envelope. */
    public static Map<String, Object> handle(Call c, Set<String> namespaces, String operation, Handler handler)
            throws Exception {
        String version = "1.2".equals(c.str("soap_version")) ? "1.2" : "1.1";
        try {
            return handler.run(c, read(c, version, namespaces, operation));
        } catch (Fault f) {
            c.errorKind(f.errorKind);
            return fault(version, f.code, f.getMessage(), f.detail);
        }
    }

    static Request read(Call c, String version, Set<String> namespaces, String operation) {
        String text = c.raw("envelope", MAX_ENVELOPE);
        if (text.isBlank()) {
            throw Fault.client(UNPARSABLE);
        }
        Document doc;
        try {
            doc = XmlParser.parse(text.getBytes(StandardCharsets.UTF_8));
        } catch (IOException e) {
            throw Fault.client(UNPARSABLE);
        }
        Element root = doc.getDocumentElement();
        String expected = "1.2".equals(version) ? SOAP12 : SOAP11;
        if (!"Envelope".equals(root.getLocalName())) {
            throw Fault.client("The message is not a SOAP envelope.");
        }
        if (!expected.equals(root.getNamespaceURI())) {
            throw new Fault("VersionMismatch", "The envelope namespace does not match the SOAP version of the request.",
                    null, "bad_request");
        }
        Element header = null;
        Element body = null;
        for (Node n = root.getFirstChild(); n != null; n = n.getNextSibling()) {
            if (n instanceof Element e && expected.equals(e.getNamespaceURI())) {
                if ("Header".equals(e.getLocalName()) && header == null && body == null) {
                    header = e;
                } else if ("Body".equals(e.getLocalName()) && body == null) {
                    body = e;
                }
            }
        }
        if (body == null) {
            throw Fault.client("The envelope has no Body.");
        }
        Element op = firstElement(body);
        if (op == null || !operation.equals(op.getLocalName()) || !namespaces.contains(op.getNamespaceURI())) {
            throw Fault.client("The message does not match the SOAPAction.");
        }
        return new Request(version, header, op);
    }

    // ------------------------------------------------------------------------------------------ reading

    public static Element firstElement(Node parent) {
        for (Node n = parent.getFirstChild(); n != null; n = n.getNextSibling()) {
            if (n instanceof Element e) {
                return e;
            }
        }
        return null;
    }

    /** The first child element `name` in namespace `ns`, or null. */
    public static Element child(Element parent, String ns, String name) {
        for (Node n = parent.getFirstChild(); n != null; n = n.getNextSibling()) {
            if (n instanceof Element e && name.equals(e.getLocalName()) && ns.equals(e.getNamespaceURI())) {
                return e;
            }
        }
        return null;
    }

    /** The text of child `name` in namespace `ns` (trimmed), or "" when it is missing. */
    public static String text(Element parent, String ns, String name) {
        Element e = child(parent, ns, name);
        return e == null ? "" : e.getTextContent().trim();
    }

    // ------------------------------------------------------------------------------------------ writing

    static Document newDocument() {
        try {
            DocumentBuilderFactory f = DocumentBuilderFactory.newDefaultInstance();
            f.setNamespaceAware(true);
            return f.newDocumentBuilder().newDocument();
        } catch (ParserConfigurationException e) {
            throw new IllegalStateException("DOM cannot be created", e);
        }
    }

    /** A child element in the parent's namespace and prefix, with optional text. */
    public static Element add(Element parent, String localName, String text) {
        String prefix = parent.getPrefix();
        Element e = parent.getOwnerDocument().createElementNS(parent.getNamespaceURI(),
                prefix == null ? localName : prefix + ":" + localName);
        if (text != null) {
            e.setTextContent(text);
        }
        parent.appendChild(e);
        return e;
    }

    /** A 200 response: Envelope / Body / svc:{operation}Response, filled by `writer`. */
    public static Map<String, Object> respond(Request rq, String ns, String prefix, String operation, Writer writer) {
        Document doc = newDocument();
        Element body = envelope(doc, rq.version());
        Element response = doc.createElementNS(ns, prefix + ":" + operation + "Response");
        response.setAttributeNS("http://www.w3.org/2000/xmlns/", "xmlns:" + prefix, ns);
        body.appendChild(response);
        writer.write(response);
        return reply(200, rq.version(), doc);
    }

    /** A fault envelope in the request's SOAP version. `code` uses the SOAP 1.1 names (Client, Server,
     * VersionMismatch); SOAP 1.2 gets Sender, Receiver and VersionMismatch. */
    public static Map<String, Object> fault(String version, String code, String reason, Writer detail) {
        Document doc = newDocument();
        Element body = envelope(doc, version);
        String ns = "1.2".equals(version) ? SOAP12 : SOAP11;
        Element fault = doc.createElementNS(ns, "soap:Fault");
        body.appendChild(fault);
        int status = 500;
        if ("1.2".equals(version)) {
            String value = switch (code) {
                case "Client" -> "Sender";
                case "Server" -> "Receiver";
                default -> code;
            };
            if ("Sender".equals(value)) {
                status = 400;
            }
            Element codeEl = add(fault, "Code", null);
            add(codeEl, "Value", "soap:" + value);
            Element reasonEl = add(fault, "Reason", null);
            Element textEl = add(reasonEl, "Text", reason);
            textEl.setAttributeNS("http://www.w3.org/XML/1998/namespace", "xml:lang", "en");
            if (detail != null) {
                detail.write(add(fault, "Detail", null));
            }
        } else {
            fault.appendChild(plain(doc, "faultcode", "soap:" + code));
            fault.appendChild(plain(doc, "faultstring", reason));
            if (detail != null) {
                Element d = plain(doc, "detail", null);
                fault.appendChild(d);
                detail.write(d);
            }
        }
        return reply(status, version, doc);
    }

    /** An element in a service namespace under a fault detail (the detail itself is unqualified in SOAP 1.1). */
    public static Element addNs(Element parent, String ns, String prefix, String localName, String text) {
        Element e = parent.getOwnerDocument().createElementNS(ns, prefix + ":" + localName);
        if (text != null) {
            e.setTextContent(text);
        }
        parent.appendChild(e);
        return e;
    }

    private static Element plain(Document doc, String name, String text) {
        Element e = doc.createElementNS(null, name);
        if (text != null) {
            e.setTextContent(text);
        }
        return e;
    }

    private static Element envelope(Document doc, String version) {
        String ns = "1.2".equals(version) ? SOAP12 : SOAP11;
        Element env = doc.createElementNS(ns, "soap:Envelope");
        env.setAttributeNS("http://www.w3.org/2000/xmlns/", "xmlns:soap", ns);
        doc.appendChild(env);
        Element body = doc.createElementNS(ns, "soap:Body");
        env.appendChild(body);
        return body;
    }

    private static Map<String, Object> reply(int status, String version, Document doc) {
        String xml;
        try {
            xml = new String(XmlParser.serialize(doc), StandardCharsets.UTF_8);
        } catch (IOException e) {
            throw new IllegalStateException("SOAP response could not be written", e);
        }
        Map<String, Object> m = new LinkedHashMap<>();
        m.put("status", status);
        m.put("content_type", "1.2".equals(version) ? "application/soap+xml; charset=utf-8" : "text/xml; charset=utf-8");
        m.put("body", xml);
        return m;
    }
}
