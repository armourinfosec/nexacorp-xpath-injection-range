package com.nexacorp.crm;

import java.util.List;
import java.util.Map;
import javax.xml.XMLConstants;
import javax.xml.xpath.XPath;
import javax.xml.xpath.XPathConstants;
import javax.xml.xpath.XPathExpressionException;
import javax.xml.xpath.XPathFactory;
import javax.xml.xpath.XPathFactoryConfigurationException;
import org.w3c.dom.Element;
import org.w3c.dom.Node;
import org.w3c.dom.NodeList;

/**
 * XPath 1.0 through the JDK's built-in javax.xml.xpath implementation. Secure processing is on (no extension
 * functions), no function resolver or namespace context is ever set, and the JDK's default expression limits
 * (jdk.xml.xpathExprGrpLimit=10, jdk.xml.xpathExprOpLimit=100) stay in force.
 */
public final class Xpath {
    private static final XPathFactory FACTORY = createFactory();

    private Xpath() {
    }

    private static XPathFactory createFactory() {
        XPathFactory f = XPathFactory.newDefaultInstance();
        try {
            f.setFeature(XMLConstants.FEATURE_SECURE_PROCESSING, true);
        } catch (XPathFactoryConfigurationException e) {
            throw new IllegalStateException("XPath secure processing cannot be enabled", e);
        }
        return f;
    }

    /** The implementation class, for example com.sun.org.apache.xpath.internal.jaxp.XPathFactoryImpl. */
    public static String implementation() {
        return FACTORY.getClass().getName();
    }

    public static boolean secureProcessing() {
        try {
            return FACTORY.getFeature(XMLConstants.FEATURE_SECURE_PROCESSING);
        } catch (XPathFactoryConfigurationException e) {
            return false;
        }
    }

    /** A new XPath object without variables. XPath objects are not thread-safe: one per call. */
    public static XPath create() {
        synchronized (FACTORY) {
            return FACTORY.newXPath();
        }
    }

    /** A new XPath object whose $variables are supplied by an XPathVariableResolver. */
    public static XPath create(Map<String, ?> variables) {
        XPath xp = create();
        Map<String, ?> vars = Map.copyOf(variables);
        xp.setXPathVariableResolver(name -> vars.get(name.getLocalPart()));
        return xp;
    }

    // Helpers for server-written expressions (no request input) used by the always-safe operations.

    public static List<Element> elements(Node context, String expression) {
        try {
            return Util.elements((NodeList) create().evaluate(expression, context, XPathConstants.NODESET));
        } catch (XPathExpressionException e) {
            throw new IllegalStateException("Constant expression failed: " + expression, e);
        }
    }

    public static List<Element> elements(Node context, String expression, Map<String, ?> variables) {
        try {
            return Util.elements((NodeList) create(variables).evaluate(expression, context, XPathConstants.NODESET));
        } catch (XPathExpressionException e) {
            throw new IllegalStateException("Bound expression failed: " + expression, e);
        }
    }

    public static Element element(Node context, String expression) {
        List<Element> list = elements(context, expression);
        return list.isEmpty() ? null : list.get(0);
    }

    public static Element element(Node context, String expression, Map<String, ?> variables) {
        List<Element> list = elements(context, expression, variables);
        return list.isEmpty() ? null : list.get(0);
    }
}
