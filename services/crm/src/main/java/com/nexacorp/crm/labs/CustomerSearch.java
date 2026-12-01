package com.nexacorp.crm.labs;

import com.nexacorp.crm.Call;
import com.nexacorp.crm.OpError;
import com.nexacorp.crm.Util;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import javax.xml.xpath.XPathConstants;
import javax.xml.xpath.XPathExpressionException;
import org.w3c.dom.Attr;
import org.w3c.dom.Document;
import org.w3c.dom.Element;
import org.w3c.dom.Node;
import org.w3c.dom.NodeList;

/** Case-insensitive customer search (customers.search). */
public final class CustomerSearch {
    static final int MAX_RESULTS = 50;
    static final int SUMMARY_LENGTH = 160;

    private CustomerSearch() {
    }

    public static Map<String, Object> search(Call c) {
        c.requireRole("crm-read");
        String q = c.str("q").trim().toLowerCase(Locale.ROOT);
        List<Map<String, Object>> results;
        try {
            results = c.secure() ? secureSearch(c, q) : vulnerableSearch(c, q);
        } catch (XPathExpressionException e) {
            throw new OpError("query_error", "Search failed. Try a different search.");
        }
        if (results.size() > MAX_RESULTS) {
            results = new ArrayList<>(results.subList(0, MAX_RESULTS));
        }
        for (Map<String, Object> r : results) {
            if ("customer".equals(r.get("type"))) {
                c.select((String) r.get("id"));
            }
        }
        return Map.of("results", results);
    }

    // @region vulnerable
    // Root cause: the search text is concatenated inside contains() inside a predicate; "')]" closes
    // both, "|" appends any node set, and the renderer shows whatever nodes come back.
    static List<Map<String, Object>> vulnerableSearch(Call c, String q) throws XPathExpressionException {
        String expr = "/crm/customers/customer[contains(translate(name,'ABCDEFGHIJKLMNOPQRSTUVWXYZ',"
                + "'abcdefghijklmnopqrstuvwxyz'),'" + q + "')]";
        c.expression(expr);
        NodeList nodes = (NodeList) c.xpath().evaluate(expr, c.doc(), XPathConstants.NODESET);
        List<Map<String, Object>> results = new ArrayList<>();
        for (Node n : Util.nodes(nodes)) {
            results.add(renderAny(n));
        }
        return results;
    }
    // @endregion

    // @region secure
    // Defence: $q is bound by an XPathVariableResolver, and only customer elements are rendered,
    // from allowlisted fields.
    static List<Map<String, Object>> secureSearch(Call c, String q) throws XPathExpressionException {
        String expr = "/crm/customers/customer[contains(translate(name,'ABCDEFGHIJKLMNOPQRSTUVWXYZ',"
                + "'abcdefghijklmnopqrstuvwxyz'), $q)]";
        c.expression(expr);
        NodeList nodes = (NodeList) c.xpath(Map.of("q", q)).evaluate(expr, c.doc(), XPathConstants.NODESET);
        List<Map<String, Object>> results = new ArrayList<>();
        for (Node n : Util.nodes(nodes)) {
            if (n instanceof Element e && "customer".equals(e.getTagName())) {
                results.add(renderCustomer(e));
            }
        }
        return results;
    }
    // @endregion

    static Map<String, Object> renderCustomer(Element e) {
        return row("customer", e.getAttribute("id"), Util.childText(e, "name"),
                Util.childText(e, "industry") + " · " + e.getAttribute("region") + " · " + e.getAttribute("segment"));
    }

    /** The generic result renderer: type, id, name and a 160-character summary of any node. */
    static Map<String, Object> renderAny(Node n) {
        if (n instanceof Element e) {
            if ("customer".equals(e.getTagName())) {
                return renderCustomer(e);
            }
            return row(e.getTagName(), e.getAttribute("id"), Util.childText(e, "name"),
                    Util.cut(Util.normalizeSpace(e.getTextContent()), SUMMARY_LENGTH));
        }
        if (n instanceof Attr a) {
            return row("@" + a.getName(), "", "", Util.cut(a.getValue(), SUMMARY_LENGTH));
        }
        String text = n instanceof Document d ? d.getDocumentElement().getTextContent() : n.getTextContent();
        return row(n.getNodeName(), "", "", Util.cut(Util.normalizeSpace(text == null ? "" : text), SUMMARY_LENGTH));
    }

    private static Map<String, Object> row(String type, String id, String name, String summary) {
        Map<String, Object> m = new LinkedHashMap<>();
        m.put("type", type);
        m.put("id", id);
        m.put("name", name);
        m.put("summary", summary);
        return m;
    }
}
