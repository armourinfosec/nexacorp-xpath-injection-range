package com.nexacorp.crm.labs;

import com.nexacorp.crm.Call;
import com.nexacorp.crm.Util;
import com.nexacorp.crm.Xpath;
import java.time.Instant;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.regex.Pattern;
import javax.xml.xpath.XPathConstants;
import javax.xml.xpath.XPathExpressionException;
import org.w3c.dom.Element;

/**
 * Customer balance: GET /api/v2/customers/{id}/balance (rest.customer_balance, current and safe in both builds),
 * and the retired GET /api/v1/customer-balance?customer= (rest.v1_customer_balance), which is still routed.
 */
public final class LegacyBalance {
    static final Pattern CUSTOMER_ID = Pattern.compile("C-\\d{5}");
    static final String CUSTOMER = "/crm/customers/customer[@id=$id]";

    private LegacyBalance() {
    }

    public static Map<String, Object> current(Call c) {
        String id = c.str("id").trim();
        Element customer = CUSTOMER_ID.matcher(id).matches() ? find(c, id) : null;
        if (customer == null) {
            return Rest.error(c, 404, "not_found", "No customer has that id.", "not_found");
        }
        c.select(id);
        return Rest.reply(balance(customer));
    }

    public static Map<String, Object> v1(Call c) {
        String customer = c.str("customer").trim();
        return c.secure() ? secureV1(c, customer) : vulnerableV1(c, customer);
    }

    // @region vulnerable
    // Root cause: v1 was never switched off. It still pastes the id into the expression, parses whatever
    // the expression returns as a number, and its error handler sends the exception message to the client.
    static Map<String, Object> vulnerableV1(Call c, String customer) {
        String expr = "string(/crm/customers/customer[@id='" + customer + "']/billing/annual-value)";
        c.expression(expr);
        String value;
        try {
            value = (String) c.xpath().evaluate(expr, c.doc(), XPathConstants.STRING);
        } catch (XPathExpressionException e) {
            return v1Error(c, e.getClass().getName(), String.valueOf(e.getMessage()));
        }
        if (value.isBlank()) {
            return Rest.error(c, 404, "not_found", "Customer not found", "not_found");
        }
        try {
            long annual = Long.parseLong(value.trim());
            Map<String, Object> out = new LinkedHashMap<>();
            out.put("customer", customer);
            out.put("annualValue", annual);
            return Rest.reply(out);
        } catch (NumberFormatException e) {
            return v1Error(c, "java.lang.NumberFormatException", e.getMessage());
        }
    }

    /** The v1 framework's default error body (exception class and message included). */
    static Map<String, Object> v1Error(Call c, String exception, String message) {
        c.errorKind("internal");
        Map<String, Object> body = new LinkedHashMap<>();
        body.put("timestamp", Instant.now().toString());
        body.put("status", 500);
        body.put("error", "Internal Server Error");
        body.put("exception", exception);
        body.put("message", message);
        body.put("path", "/api/v1/customer-balance");
        return Rest.reply(500, body);
    }
    // @endregion

    // @region secure
    // Defence: the id is validated and bound as $id, the value is read from a known element, and errors are
    // generic. (Retiring v1 at the gateway would be the real fix; this build keeps the route for parity.)
    static Map<String, Object> secureV1(Call c, String customer) {
        c.expression(CUSTOMER);
        Element row = CUSTOMER_ID.matcher(customer).matches() ? find(c, customer) : null;
        if (row == null) {
            return Rest.error(c, 404, "not_found", "Customer not found", "not_found");
        }
        Object annual = balance(row).get("annual_value");
        if (!(annual instanceof Long)) {
            return Rest.error(c, 500, "internal", "The balance could not be read.", "internal");
        }
        Map<String, Object> out = new LinkedHashMap<>();
        out.put("customer", customer);
        out.put("annualValue", annual);
        return Rest.reply(out);
    }
    // @endregion

    static Element find(Call c, String id) {
        c.expression(CUSTOMER);
        return Xpath.element(c.doc(), CUSTOMER, Map.of("id", id));
    }

    static Map<String, Object> balance(Element customer) {
        Element billing = Util.child(customer, "billing");
        Map<String, Object> out = new LinkedHashMap<>();
        out.put("customer", customer.getAttribute("id"));
        out.put("name", Util.childText(customer, "name"));
        out.put("currency", billing == null ? "" : billing.getAttribute("currency"));
        out.put("annual_value", Util.number(billing == null ? "" : Util.childText(billing, "annual-value")));
        out.put("terms", billing == null ? "" : Util.childText(billing, "terms"));
        return out;
    }
}
