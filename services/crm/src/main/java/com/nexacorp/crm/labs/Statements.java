package com.nexacorp.crm.labs;

import com.nexacorp.crm.Call;
import com.nexacorp.crm.Util;
import java.math.BigDecimal;
import java.math.RoundingMode;
import java.time.Instant;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.regex.Pattern;
import javax.xml.xpath.XPathConstants;
import javax.xml.xpath.XPathExpressionException;
import org.w3c.dom.Attr;
import org.w3c.dom.Element;
import org.w3c.dom.Node;
import org.w3c.dom.NodeList;

/**
 * Customer statements: GET /api/v2/customers/{id}/statements?from= (rest.customer_statements). The invoices of a
 * customer issued from a year or a month on, with their total. Requests that still send
 * {@code Accept: application/vnd.nexacorp.v1+json} (app releases before 5.0) are answered by the old handler, with
 * the old media type and the old framework's error body. The API gateway's rule set and a length limit on from
 * apply in both builds.
 */
public final class Statements {
    public static final String V1_TYPE = "application/vnd.nexacorp.v1+json";
    static final int MAX_FROM = 96;
    /** The API gateway's request rules (WAF), applied to the path and query values. */
    static final List<Pattern> GATEWAY_RULES = List.of(Pattern.compile("\\|"), Pattern.compile("//"),
            Pattern.compile("(?i)\\bor\\b"), Pattern.compile("(?i)\\band\\b"), Pattern.compile("(?i)concat\\s*\\("));
    static final Pattern PERIOD = Pattern.compile("(\\d{4}(-\\d{2})?)?");
    static final String BOUND = "/crm/customers/customer[@id=$id]/billing/invoices/invoice/@amount"
            + "[starts-with(../@issued,$from)]";

    private Statements() {
    }

    public static Map<String, Object> statements(Call c) {
        String id = c.str("id").trim();
        String from = c.str("from").trim();
        boolean v1 = c.str("accept").toLowerCase(Locale.ROOT).contains(V1_TYPE);
        for (Pattern rule : GATEWAY_RULES) {
            if (rule.matcher(id).find() || rule.matcher(from).find()) {
                return Rest.error(c, 403, "request_blocked",
                        "The request was blocked by the API gateway's security rules.", "forbidden");
            }
        }
        if (from.length() > MAX_FROM) {
            return Rest.error(c, 400, "invalid_request", "from is limited to " + MAX_FROM + " characters.",
                    "validation");
        }
        Element customer = LegacyBalance.CUSTOMER_ID.matcher(id).matches() ? LegacyBalance.find(c, id) : null;
        if (customer == null) {
            return Rest.error(c, 404, "not_found", "No customer has that id.", "not_found");
        }
        c.select(id);
        return c.secure() ? secureStatement(c, customer, from, v1) : vulnerableStatement(c, customer, from, v1);
    }

    // @region vulnerable
    // Root cause: from is pasted into a quoted literal of the expression, every node the expression selects is
    // parsed as an amount, and the old handler, still answering the v1 media type, sends the exception class and
    // message to the client.
    static Map<String, Object> vulnerableStatement(Call c, Element customer, String from, boolean v1) {
        String id = customer.getAttribute("id");
        String expr = "/crm/customers/customer[@id='" + id + "']/billing/invoices/invoice/@amount"
                + "[starts-with(../@issued,'" + from + "')]";
        c.expression(expr);
        List<Node> amounts;
        try {
            amounts = Util.nodes((NodeList) c.xpath().evaluate(expr, c.doc(), XPathConstants.NODESET));
        } catch (XPathExpressionException e) {
            return failure(c, id, v1, e.getClass().getName(), String.valueOf(e.getMessage()));
        }
        List<Map<String, Object>> lines = new ArrayList<>();
        BigDecimal total = BigDecimal.ZERO;
        for (Node node : amounts) {
            try {
                BigDecimal amount = BigDecimal.valueOf(Double.parseDouble(node.getTextContent()));
                lines.add(line(node, amount));
                total = total.add(amount);
            } catch (NumberFormatException e) {
                return failure(c, id, v1, "java.lang.NumberFormatException", e.getMessage());
            }
        }
        return statement(customer, from, lines, total, v1);
    }

    /** An amount that could not be read: the old handler's error body for v1 clients, a generic error otherwise. */
    static Map<String, Object> failure(Call c, String id, boolean v1, String exception, String message) {
        if (!v1) {
            return Rest.error(c, 500, "internal", "The statement could not be produced.", "internal");
        }
        c.errorKind("internal");
        Map<String, Object> body = new LinkedHashMap<>();
        body.put("timestamp", Instant.now().toString());
        body.put("status", 500);
        body.put("error", "Internal Server Error");
        body.put("exception", exception);
        body.put("message", message);
        body.put("path", "/api/v2/customers/" + id + "/statements");
        return typed(500, body, true);
    }
    // @endregion

    // @region secure
    // Defence: from must be a year or a month and is bound as $from, with the id as $id; an amount that cannot be
    // read gives the generic error whatever the media type.
    static Map<String, Object> secureStatement(Call c, Element customer, String from, boolean v1) {
        if (!PERIOD.matcher(from).matches()) {
            return Rest.error(c, 400, "invalid_request", "from must be a year (2026) or a month (2026-03).",
                    "validation");
        }
        c.expression(BOUND);
        List<Node> amounts;
        try {
            amounts = Util.nodes((NodeList) c.xpath(Map.of("id", customer.getAttribute("id"), "from", from))
                    .evaluate(BOUND, c.doc(), XPathConstants.NODESET));
        } catch (XPathExpressionException e) {
            return Rest.error(c, 500, "internal", "The statement could not be produced.", "internal");
        }
        List<Map<String, Object>> lines = new ArrayList<>();
        BigDecimal total = BigDecimal.ZERO;
        for (Node node : amounts) {
            Object value = Util.number(node.getTextContent());
            if (!(value instanceof Number n) || !Double.isFinite(n.doubleValue())) {
                return Rest.error(c, 500, "internal", "The statement could not be produced.", "internal");
            }
            BigDecimal amount = BigDecimal.valueOf(n.doubleValue());
            lines.add(line(node, amount));
            total = total.add(amount);
        }
        return statement(customer, from, lines, total, v1);
    }
    // @endregion

    static Map<String, Object> line(Node amount, BigDecimal value) {
        Node owner = amount instanceof Attr a ? a.getOwnerElement() : amount.getParentNode();
        Element invoice = owner instanceof Element e ? e : null;
        Map<String, Object> m = new LinkedHashMap<>();
        m.put("invoice", invoice == null ? "" : invoice.getAttribute("number"));
        m.put("issued", invoice == null ? "" : invoice.getAttribute("issued"));
        m.put("amount", value.setScale(2, RoundingMode.HALF_UP).doubleValue());
        m.put("status", invoice == null ? "" : invoice.getAttribute("status"));
        return m;
    }

    static Map<String, Object> statement(Element customer, String from, List<Map<String, Object>> lines,
                                         BigDecimal total, boolean v1) {
        Element billing = Util.child(customer, "billing");
        Map<String, Object> out = new LinkedHashMap<>();
        out.put("customer", customer.getAttribute("id"));
        out.put("name", Util.childText(customer, "name"));
        out.put("from", from);
        out.put("currency", billing == null ? "" : billing.getAttribute("currency"));
        out.put("lines", lines);
        out.put("total", total.setScale(2, RoundingMode.HALF_UP).doubleValue());
        return typed(200, out, v1);
    }

    /** A reply in the media type the client asked for (the v1 media type for old app releases). */
    static Map<String, Object> typed(int status, Object payload, boolean v1) {
        Map<String, Object> reply = Rest.reply(status, payload);
        if (v1) {
            reply.put("content_type", V1_TYPE);
        }
        return reply;
    }
}
