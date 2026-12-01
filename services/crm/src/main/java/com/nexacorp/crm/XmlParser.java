package com.nexacorp.crm;

import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.LinkedHashMap;
import java.util.Map;
import javax.xml.XMLConstants;
import javax.xml.parsers.DocumentBuilder;
import javax.xml.parsers.DocumentBuilderFactory;
import javax.xml.parsers.ParserConfigurationException;
import javax.xml.transform.OutputKeys;
import javax.xml.transform.Transformer;
import javax.xml.transform.TransformerException;
import javax.xml.transform.TransformerFactory;
import javax.xml.transform.dom.DOMSource;
import javax.xml.transform.stream.StreamResult;
import org.w3c.dom.Document;
import org.xml.sax.ErrorHandler;
import org.xml.sax.SAXException;
import org.xml.sax.SAXParseException;

/**
 * The only XML parser in the service, hardened identically in both modes: DOCTYPE declarations are refused,
 * entities are never resolved, nothing external is loaded, XInclude is off and documents are capped at 4 MB.
 */
public final class XmlParser {
    public static final int MAX_DOCUMENT_BYTES = 4 * 1024 * 1024;
    static final String XINCLUDE_NS = "http://www.w3.org/2001/XInclude";

    private XmlParser() {
    }

    /** Raised when a document is refused (DOCTYPE, malformed, oversized, XInclude). */
    public static final class Rejected extends IOException {
        private static final long serialVersionUID = 1L;

        Rejected(String message, Throwable cause) {
            super(message, cause);
        }
    }

    static DocumentBuilderFactory factory() throws ParserConfigurationException {
        DocumentBuilderFactory f = DocumentBuilderFactory.newDefaultInstance();
        f.setFeature("http://apache.org/xml/features/disallow-doctype-decl", true);
        f.setFeature(XMLConstants.FEATURE_SECURE_PROCESSING, true);
        f.setFeature("http://xml.org/sax/features/external-general-entities", false);
        f.setFeature("http://xml.org/sax/features/external-parameter-entities", false);
        f.setFeature("http://apache.org/xml/features/nonvalidating/load-external-dtd", false);
        f.setFeature("http://apache.org/xml/features/dom/defer-node-expansion", false);
        f.setXIncludeAware(false);
        f.setExpandEntityReferences(false);
        f.setAttribute(XMLConstants.ACCESS_EXTERNAL_DTD, "");
        f.setAttribute(XMLConstants.ACCESS_EXTERNAL_SCHEMA, "");
        f.setNamespaceAware(true);
        f.setValidating(false);
        return f;
    }

    /** The parser settings in force, as reported by /v1/control/info. */
    public static Map<String, Object> settings() {
        Map<String, Object> m = new LinkedHashMap<>();
        m.put("resolve_entities", false);
        m.put("load_dtd", false);
        m.put("network", false);
        m.put("doctype", "rejected");
        m.put("max_body_bytes", Server.MAX_BODY_BYTES);
        m.put("max_document_bytes", MAX_DOCUMENT_BYTES);
        m.put("extension_functions", "none");
        return m;
    }

    public static Document parse(Path path) throws IOException {
        long size = Files.size(path);
        if (size > MAX_DOCUMENT_BYTES) {
            throw new Rejected("Document is larger than " + MAX_DOCUMENT_BYTES + " bytes: " + path.getFileName(), null);
        }
        return parse(Files.readAllBytes(path));
    }

    public static Document parse(byte[] xml) throws IOException {
        if (xml.length > MAX_DOCUMENT_BYTES) {
            throw new Rejected("Document is larger than " + MAX_DOCUMENT_BYTES + " bytes", null);
        }
        try {
            DocumentBuilder builder = factory().newDocumentBuilder();
            builder.setErrorHandler(SILENT);
            builder.setEntityResolver((publicId, systemId) -> {
                throw new SAXException("External resources are not loaded");
            });
            Document doc;
            try (InputStream in = new ByteArrayInputStream(xml)) {
                doc = builder.parse(in);
            }
            if (doc.getDoctype() != null) {
                throw new Rejected("Documents with a DOCTYPE are not accepted", null);
            }
            if (doc.getElementsByTagNameNS(XINCLUDE_NS, "*").getLength() > 0) {
                throw new Rejected("XInclude elements are not accepted", null);
            }
            return doc;
        } catch (SAXException e) {
            throw new Rejected("Document rejected: " + e.getMessage(), e);
        } catch (ParserConfigurationException e) {
            throw new IllegalStateException("XML parser cannot be configured", e);
        }
    }

    public static byte[] serialize(Document doc) throws IOException {
        try {
            TransformerFactory tf = TransformerFactory.newDefaultInstance();
            tf.setFeature(XMLConstants.FEATURE_SECURE_PROCESSING, true);
            tf.setAttribute(XMLConstants.ACCESS_EXTERNAL_DTD, "");
            tf.setAttribute(XMLConstants.ACCESS_EXTERNAL_STYLESHEET, "");
            Transformer t = tf.newTransformer();
            t.setOutputProperty(OutputKeys.METHOD, "xml");
            t.setOutputProperty(OutputKeys.ENCODING, "UTF-8");
            ByteArrayOutputStream out = new ByteArrayOutputStream(64 * 1024);
            t.transform(new DOMSource(doc), new StreamResult(out));
            return out.toByteArray();
        } catch (TransformerException e) {
            throw new IOException("Document could not be written", e);
        }
    }

    private static final ErrorHandler SILENT = new ErrorHandler() {
        @Override
        public void warning(SAXParseException e) {
            // ignored: warnings do not change the result
        }

        @Override
        public void error(SAXParseException e) throws SAXException {
            throw e;
        }

        @Override
        public void fatalError(SAXParseException e) throws SAXException {
            throw e;
        }
    };
}
