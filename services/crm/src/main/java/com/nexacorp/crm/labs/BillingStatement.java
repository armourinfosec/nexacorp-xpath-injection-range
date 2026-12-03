package com.nexacorp.crm.labs;

import com.nexacorp.crm.Call;
import com.nexacorp.crm.Util;
import com.nexacorp.crm.Xpath;
import java.math.BigDecimal;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.regex.Pattern;
import javax.xml.xpath.XPathConstants;
import javax.xml.xpath.XPathExpressionException;
import org.w3c.dom.Element;
import org.w3c.dom.Node;
import org.w3c.dom.NodeList;

/**
 * PartnerBilling SOAP service, GetAccountStatement (soap.billing_statement). Partners' finance systems authenticate
 * with a WS-Security UsernameToken (PasswordText) in the SOAP header; the statement belongs to the integration
 * account that authenticated.
 */
public final class BillingStatement {
    public static final String NS = "urn:nexacorp:billing:2024";
    static final Pattern PERIOD = Pattern.compile("\\d{4}(-\\d{2})?");
    static final String AUTH_FAILED = "The security token could not be authenticated or authorized.";

    private BillingStatement() {
    }

    public static Map<String, Object> statement(Call c) throws Exception {
        return Soap.handle(c, Set.of(NS), "GetAccountStatement", BillingStatement::run);
    }

    static Map<String, Object> run(Call c, Soap.Request rq) {
        String period = Soap.text(rq.operation(), NS, "period");
        if (!period.isEmpty() && !PERIOD.matcher(period).matches()) {
            throw Soap.Fault.client("period is a year (2026) or a month (2026-11).");
        }
        Element token = usernameToken(rq.header());
        if (token == null) {
            throw Soap.Fault.client("A WS-Security UsernameToken is required.");
        }
        String username = Soap.text(token, Soap.WSSE, "Username");
        Element passwordEl = Soap.child(token, Soap.WSSE, "Password");
        String type = passwordEl == null ? "" : passwordEl.getAttribute("Type");
        if (passwordEl == null || !(type.isEmpty() || Soap.PASSWORD_TEXT.equals(type))) {
            throw Soap.Fault.client("Only the PasswordText UsernameToken profile is supported.");
        }
        String password = passwordEl.getTextContent();
        if (username.isEmpty() || username.length() > 512 || password.length() > 512) {
            throw Soap.Fault.client(AUTH_FAILED);
        }
        Element account;
        try {
            account = c.secure() ? secureAuthenticate(c, username, password)
                    : vulnerableAuthenticate(c, username, password);
        } catch (XPathExpressionException e) {
            account = null;
        }
        if (account == null) {
            throw Soap.Fault.client(AUTH_FAILED);
        }
        Element authenticated = account;
        c.select(authenticated.getAttribute("id"));
        c.event("session.issued", authenticated.getAttribute("id"));
        return Soap.respond(rq, NS, "bil", "GetAccountStatement",
                out -> writeStatement(c, authenticated, period, out));
    }

    static Element usernameToken(Element header) {
        if (header == null) {
            return null;
        }
        Element security = Soap.child(header, Soap.WSSE, "Security");
        return security == null ? null : Soap.child(security, Soap.WSSE, "UsernameToken");
    }

    // @region vulnerable
    // Root cause: the UsernameToken's Username is concatenated into the predicate. Hashing the password does not
    // help: `and` binds tighter than `or`, so a username that adds `or 'a'='b'` keeps only its own first test.
    static Element vulnerableAuthenticate(Call c, String username, String password) throws XPathExpressionException {
        String expr = "/crm/integrations/service-accounts/account[username='" + username + "' and password-hash='"
                + Util.sha256Hex(password) + "' and @enabled='true']";
        c.expression(expr);
        Node node = (Node) c.xpath().evaluate(expr, c.doc(), XPathConstants.NODE);
        return node instanceof Element e && "account".equals(e.getTagName()) ? e : null;
    }
    // @endregion

    // @region secure
    // Defence: the username is bound as $username in a server-written expression, exactly one enabled account must
    // match, and the password hash is compared in Java in constant time.
    static Element secureAuthenticate(Call c, String username, String password) throws XPathExpressionException {
        String expr = "/crm/integrations/service-accounts/account[username=$username and @enabled='true']";
        c.expression(expr);
        NodeList nodes = (NodeList) c.xpath(Map.of("username", username))
                .evaluate(expr, c.doc(), XPathConstants.NODESET);
        if (nodes.getLength() != 1) {
            return null;
        }
        Element account = (Element) nodes.item(0);
        String stored = Util.childText(account, "password-hash");
        return !stored.isEmpty() && Util.constantTimeEquals(stored, Util.sha256Hex(password)) ? account : null;
    }
    // @endregion

    /** The statement of the authenticated integration account: its customer's invoices, or, for the treasury
     * export, the receivables of every customer. */
    static void writeStatement(Call c, Element account, String period, Element out) {
        Element acc = Soap.add(out, "account", null);
        acc.setAttribute("id", account.getAttribute("id"));
        Soap.add(acc, "username", Util.childText(account, "username"));
        Soap.add(acc, "display", Util.childText(account, "display"));
        Soap.add(acc, "scope", account.getAttribute("scope"));
        Element statement = Soap.add(out, "statement", null);
        statement.setAttribute("period", period.isEmpty() ? "all" : period);
        statement.setAttribute("currency", "GBP");
        String customerId = account.getAttribute("customer");
        if ("customer".equals(account.getAttribute("scope"))) {
            Element customer = Xpath.element(c.doc(), "/crm/customers/customer[@id=$id]", Map.of("id", customerId));
            if (customer == null) {
                return;
            }
            statement.setAttribute("customer", customerId);
            Soap.add(statement, "customerName", Util.childText(customer, "name"));
            for (Element inv : invoices(customer, period)) {
                Element line = Soap.add(statement, "invoice", null);
                line.setAttribute("number", inv.getAttribute("number"));
                line.setAttribute("issued", inv.getAttribute("issued"));
                line.setAttribute("status", inv.getAttribute("status"));
                line.setTextContent(inv.getAttribute("amount"));
            }
            return;
        }
        // Treasury export: outstanding receivables per customer (open and overdue invoices).
        for (Element customer : Xpath.elements(c.doc(), "/crm/customers/customer")) {
            BigDecimal open = BigDecimal.ZERO;
            BigDecimal overdue = BigDecimal.ZERO;
            for (Element inv : invoices(customer, period)) {
                BigDecimal amount = new BigDecimal(inv.getAttribute("amount"));
                if ("open".equals(inv.getAttribute("status"))) {
                    open = open.add(amount);
                } else if ("overdue".equals(inv.getAttribute("status"))) {
                    overdue = overdue.add(amount);
                }
            }
            if (open.signum() == 0 && overdue.signum() == 0) {
                continue;
            }
            Element line = Soap.add(statement, "receivable", null);
            line.setAttribute("customer", customer.getAttribute("id"));
            Soap.add(line, "customerName", Util.childText(customer, "name"));
            Soap.add(line, "open", open.toPlainString());
            Soap.add(line, "overdue", overdue.toPlainString());
        }
    }

    static List<Element> invoices(Element customer, String period) {
        return Xpath.elements(customer, "billing/invoices/invoice[$p='' or starts-with(@issued, $p)]",
                Map.of("p", period));
    }
}
