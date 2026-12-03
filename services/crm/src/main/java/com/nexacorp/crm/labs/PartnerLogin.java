package com.nexacorp.crm.labs;

import com.nexacorp.crm.Call;
import com.nexacorp.crm.OpError;
import com.nexacorp.crm.Util;
import java.util.List;
import java.util.Map;
import javax.xml.xpath.XPath;
import javax.xml.xpath.XPathConstants;
import javax.xml.xpath.XPathExpressionException;
import org.w3c.dom.Element;
import org.w3c.dom.Node;
import org.w3c.dom.NodeList;

/**
 * Partner GraphQL sign-in (gql.partner_login): mutation { partnerLogin(email, pin) { token } } on /partners/graphql.
 * The portal issues the partner token for the account this operation returns. Also the signed-in partner's
 * account (gql.partner_account, Query.account).
 */
public final class PartnerLogin {
    static final String FAILED = "The e-mail address or PIN is incorrect.";

    private PartnerLogin() {
    }

    public static Map<String, Object> login(Call c) {
        String email = Gql.arg(c, "email").trim();
        String pin = Gql.arg(c, "pin").trim();
        if (email.isEmpty() || pin.isEmpty()) {
            throw new OpError("validation", "Send your portal e-mail address and your API PIN.");
        }
        Element account;
        try {
            account = c.secure() ? secureLookup(c, email, pin) : vulnerableLookup(c, email, pin);
        } catch (XPathExpressionException e) {
            account = null;
        }
        if (account == null) {
            throw new OpError("invalid_credentials", FAILED);
        }
        c.select(account.getAttribute("id"));
        c.event("session.issued", account.getAttribute("id"));
        return Gql.data(Map.of("account", CustomerSignIn.account(account)));
    }

    public static Map<String, Object> account(Call c) {
        Element account = Gql.partnerAccount(c);
        c.select(account.getAttribute("id"));
        return Gql.data(CustomerSignIn.account(account));
    }

    // @region vulnerable
    // Root cause: the e-mail address and the PIN are concatenated into the predicate. The exactly-one rule limits
    // the shape of the result, not who chooses the account.
    static Element vulnerableLookup(Call c, String email, String pin) throws XPathExpressionException {
        String sel = "/crm/portal-accounts/account[email='" + email + "' and api-access/@pin='" + pin
                + "' and @status='active']";
        c.expression(sel);
        XPath xp = c.xpath();
        double n = (Double) xp.evaluate("count(" + sel + ")", c.doc(), XPathConstants.NUMBER);
        if (n != 1) {
            return null;
        }
        Node node = (Node) xp.evaluate(sel, c.doc(), XPathConstants.NODE);
        return node instanceof Element e && "account".equals(e.getTagName()) ? e : null;
    }
    // @endregion

    // @region secure
    // Defence: a server-written expression in which the e-mail address and the PIN are the bound variables $email
    // and $pin; exactly one active account must match.
    static Element secureLookup(Call c, String email, String pin) throws XPathExpressionException {
        String expr = "/crm/portal-accounts/account[email=$email and api-access/@pin=$pin and @status='active']";
        c.expression(expr);
        NodeList nodes = (NodeList) c.xpath(Map.of("email", email, "pin", pin))
                .evaluate(expr, c.doc(), XPathConstants.NODESET);
        List<Element> matches = Util.elements(nodes);
        return matches.size() == 1 ? matches.get(0) : null;
    }
    // @endregion
}
