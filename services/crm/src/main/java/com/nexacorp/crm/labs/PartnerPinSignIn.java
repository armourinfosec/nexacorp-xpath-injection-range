package com.nexacorp.crm.labs;

import com.nexacorp.crm.Call;
import com.nexacorp.crm.OpError;
import java.util.Map;
import javax.xml.xpath.XPathConstants;
import javax.xml.xpath.XPathExpressionException;
import org.w3c.dom.Element;
import org.w3c.dom.Node;

/**
 * Partner API sign-in (rest.partner_session): POST /api/v2/partner/sessions {"account": 10023, "pin": 32571365}.
 * The OpenAPI document declares both fields as integers.
 */
public final class PartnerPinSignIn {
    static final String FAILED = "The account number or PIN is incorrect.";

    private PartnerPinSignIn() {
    }

    public static Map<String, Object> session(Call c) {
        Map<String, Object> body = Rest.jsonObject(c);
        Element account;
        try {
            account = c.secure() ? secureLookup(c, body.get("account"), body.get("pin"))
                    : vulnerableLookup(c, body.get("account"), body.get("pin"));
        } catch (XPathExpressionException e) {
            account = null;
        }
        if (account == null) {
            throw new OpError("invalid_credentials", FAILED);
        }
        c.select(account.getAttribute("id"));
        c.event("session.issued", account.getAttribute("id"));
        return Map.of("account", CustomerSignIn.account(account));
    }

    // @region vulnerable
    // Root cause: integers are formatted into the expression without quotes, which is safe for numbers. But a
    // string is accepted too ("older app versions sent strings") and goes into the same unquoted position.
    static Element vulnerableLookup(Call c, Object account, Object pin) throws XPathExpressionException {
        String number = legacyValue(account);
        String code = legacyValue(pin);
        if (number == null || code == null) {
            throw new OpError("validation", "Send the account number and the PIN.");
        }
        String expr = "/crm/portal-accounts/account[number='CA-" + number + "' and api-access/@pin=" + code
                + " and api-access/@enabled='true' and @status='active']";
        c.expression(expr);
        Node node = (Node) c.xpath().evaluate(expr, c.doc(), XPathConstants.NODE);
        return node instanceof Element e && "account".equals(e.getTagName()) ? e : null;
    }

    static String legacyValue(Object value) {
        if (value instanceof Long n) {
            return Long.toString(n);
        }
        if (value instanceof String s && !s.isBlank()) {
            return s.trim();
        }
        return null;
    }
    // @endregion

    // @region secure
    // Defence: the types the API documents are enforced (JSON integers only), and the values reach a
    // server-written expression only as the bound variables $number and $pin.
    static Element secureLookup(Call c, Object account, Object pin) throws XPathExpressionException {
        if (!(account instanceof Long number) || !(pin instanceof Long code) || number < 0 || code < 0) {
            throw new OpError("validation", "account and pin must be JSON integers.");
        }
        String expr = "/crm/portal-accounts/account[number=$number and number(api-access/@pin)=$pin"
                + " and api-access/@enabled='true' and @status='active']";
        c.expression(expr);
        Node node = (Node) c.xpath(Map.of("number", "CA-" + number, "pin", (double) code))
                .evaluate(expr, c.doc(), XPathConstants.NODE);
        return node instanceof Element e ? e : null;
    }
    // @endregion
}
