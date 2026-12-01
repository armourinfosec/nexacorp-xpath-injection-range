package com.nexacorp.crm.labs;

import com.nexacorp.crm.Call;
import com.nexacorp.crm.OpError;
import com.nexacorp.crm.Util;
import java.util.LinkedHashMap;
import java.util.Map;
import javax.xml.xpath.XPath;
import javax.xml.xpath.XPathConstants;
import javax.xml.xpath.XPathExpressionException;
import org.w3c.dom.Element;
import org.w3c.dom.Node;
import org.w3c.dom.NodeList;

/** Customer portal sign-in (portal.signin). */
public final class CustomerSignIn {
    static final String FAILED = "We couldn't sign you in. Check your e-mail address and password.";

    private CustomerSignIn() {
    }

    public static Map<String, Object> signin(Call c) {
        String email = c.str("email").trim();
        String password = c.str("password");
        if (!email.contains("@")) {
            throw new OpError("validation", "Enter the e-mail address you registered with.");
        }
        Node node;
        try {
            node = c.secure() ? secureAuthenticate(c, email, password) : vulnerableAuthenticate(c, email, password);
        } catch (XPathExpressionException e) {
            node = null;
        }
        if (!(node instanceof Element account) || !"account".equals(account.getTagName())) {
            throw new OpError("invalid_credentials", FAILED);
        }
        c.select(account.getAttribute("id"));
        c.event("session.issued", account.getAttribute("id"));
        return Map.of("account", account(account));
    }

    // @region vulnerable
    // Root cause: the e-mail is concatenated into the predicate. The exactly-one rule limits the
    // shape of the result, not who chooses the account.
    static Node vulnerableAuthenticate(Call c, String email, String password) throws XPathExpressionException {
        String sel = "/crm/portal-accounts/account[email='" + email + "' and password-hash='"
                + Util.sha256Hex(password) + "' and @status='active']";
        c.expression(sel);
        XPath xp = c.xpath();
        double n = (Double) xp.evaluate("count(" + sel + ")", c.doc(), XPathConstants.NUMBER);
        if (n != 1) {
            return null;
        }
        return (Node) xp.evaluate(sel, c.doc(), XPathConstants.NODE);
    }
    // @endregion

    // @region secure
    // Defence: a server-written expression with $email bound by an XPathVariableResolver; the
    // password is checked in Java with a constant-time comparison.
    static Node secureAuthenticate(Call c, String email, String password) throws XPathExpressionException {
        String expr = "/crm/portal-accounts/account[email=$email and @status='active']";
        c.expression(expr);
        NodeList nodes = (NodeList) c.xpath(Map.of("email", email)).evaluate(expr, c.doc(), XPathConstants.NODESET);
        if (nodes.getLength() != 1) {
            return null;
        }
        Element account = (Element) nodes.item(0);
        String stored = Util.childText(account, "password-hash");
        boolean match = !stored.isEmpty() && Util.constantTimeEquals(stored, Util.sha256Hex(password));
        return match ? account : null;
    }
    // @endregion

    /** The account fields returned to the portal (also used by password recovery). */
    public static Map<String, Object> account(Element account) {
        Element company = Util.child(account, "company");
        Map<String, Object> m = new LinkedHashMap<>();
        m.put("id", account.getAttribute("id"));
        m.put("number", Util.childText(account, "number"));
        m.put("company", Util.childText(account, "company"));
        m.put("customer", company == null ? "" : company.getAttribute("ref"));
        m.put("email", Util.childText(account, "email"));
        return m;
    }
}
