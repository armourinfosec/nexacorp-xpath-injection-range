package com.nexacorp.crm.labs;

import com.nexacorp.crm.Call;
import com.nexacorp.crm.Util;
import com.nexacorp.crm.Xpath;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.regex.Pattern;
import javax.xml.xpath.XPathConstants;
import javax.xml.xpath.XPathExpressionException;
import org.w3c.dom.Element;
import org.w3c.dom.NodeList;

/**
 * CustomerAccounts SOAP service: SearchAccounts (soap.accounts_search) finds customer accounts by company name for
 * the ERP integration; ReleaseEscrow (soap.accounts_release_escrow) releases a treasury escrow instruction with
 * its release key. A request guard refuses search criteria that contain ( [ / or |.
 */
public final class AccountSearch {
    public static final String NS = InvoiceTotal.NS;
    static final int MAX_RESULTS = 25;
    static final Pattern GUARDED = Pattern.compile("[(\\[/|]");
    static final Pattern ESCROW_REF = Pattern.compile("ESC-\\d{4}-\\d{3}");
    static final String INSTRUCTION = "/crm/finance/escrow/instruction[@id=$ref]";

    private AccountSearch() {
    }

    public static Map<String, Object> search(Call c) throws Exception {
        return Soap.handle(c, Set.of(NS), "SearchAccounts", AccountSearch::runSearch);
    }

    public static Map<String, Object> releaseEscrow(Call c) throws Exception {
        return Soap.handle(c, Set.of(NS), "ReleaseEscrow", AccountSearch::runRelease);
    }

    static Map<String, Object> runSearch(Call c, Soap.Request rq) {
        guard(rq.operation());
        List<Element> customers;
        try {
            customers = c.secure() ? secureSearch(c, rq.operation()) : vulnerableSearch(c, rq.operation());
        } catch (XPathExpressionException e) {
            throw Soap.Fault.client("The search criteria could not be processed.");
        }
        List<Element> shown = customers.subList(0, Math.min(MAX_RESULTS, customers.size()));
        for (Element customer : shown) {
            c.select(customer.getAttribute("id"));
        }
        return Soap.respond(rq, NS, "acc", "SearchAccounts", out -> {
            Soap.add(out, "count", String.valueOf(shown.size()));
            Element list = Soap.add(out, "accounts", null);
            for (Element customer : shown) {
                Element a = Soap.add(list, "account", null);
                a.setAttribute("id", customer.getAttribute("id"));
                Soap.add(a, "companyName", Util.childText(customer, "name"));
                Soap.add(a, "segment", customer.getAttribute("segment"));
                Soap.add(a, "region", customer.getAttribute("region"));
                Soap.add(a, "accountManager", Util.childText(customer, "account-manager"));
            }
        });
    }

    /** The request guard (both builds): text in the service's elements may not contain ( [ / or |. */
    static void guard(Element operation) {
        NodeList all = operation.getElementsByTagNameNS(NS, "*");
        for (int i = 0; i < all.getLength(); i++) {
            Element e = (Element) all.item(i);
            if (Soap.firstElement(e) == null && GUARDED.matcher(e.getTextContent()).find()) {
                throw Soap.Fault.client("The search criteria contain characters that are not allowed.");
            }
        }
    }

    // @region vulnerable
    // Root cause: the handler takes the first element named companyName in any namespace, while the guard only
    // looked at elements in the service namespace; the value is then concatenated into the predicate.
    static List<Element> vulnerableSearch(Call c, Element operation) throws XPathExpressionException {
        NodeList named = operation.getElementsByTagNameNS("*", "companyName");
        String name = named.getLength() == 0 ? "" : named.item(0).getTextContent().trim();
        if (name.isEmpty()) {
            throw Soap.Fault.client("criteria/companyName is required.");
        }
        String expr = "/crm/customers/customer[contains(name,'" + name + "')]";
        c.expression(expr);
        return Util.elements((NodeList) c.xpath().evaluate(expr, c.doc(), XPathConstants.NODESET));
    }
    // @endregion

    // @region secure
    // Defence: only criteria/companyName in the service namespace is read (the element the guard checked), and the
    // value reaches a server-written expression as the bound $name.
    static List<Element> secureSearch(Call c, Element operation) throws XPathExpressionException {
        Element criteria = Soap.child(operation, NS, "criteria");
        String name = criteria == null ? "" : Soap.text(criteria, NS, "companyName");
        if (name.isEmpty()) {
            throw Soap.Fault.client("criteria/companyName is required.");
        }
        String expr = "/crm/customers/customer[contains(name, $name)]";
        c.expression(expr);
        return Util.elements((NodeList) c.xpath(Map.of("name", name))
                .evaluate(expr, c.doc(), XPathConstants.NODESET));
    }
    // @endregion

    /** ReleaseEscrow: the same in both builds (rate-limited, constant-time key check). */
    static Map<String, Object> runRelease(Call c, Soap.Request rq) {
        String reference = Soap.text(rq.operation(), NS, "reference");
        String key = Soap.text(rq.operation(), NS, "releaseKey");
        if (!ESCROW_REF.matcher(reference).matches() || key.isEmpty() || key.length() > 64) {
            throw Soap.Fault.client("reference and releaseKey are required.");
        }
        if (!c.lab().limiter().tryAcquire("escrow.release")) {
            throw Soap.Fault.client("Too many release attempts. Try again later.");
        }
        c.expression(INSTRUCTION);
        Element instruction = Xpath.element(c.doc(), INSTRUCTION, Map.of("ref", reference));
        String stored = instruction == null ? "" : instruction.getAttribute("release-key");
        if (stored.isEmpty() || !Util.constantTimeEquals(stored, key)) {
            throw Soap.Fault.client("The release key is not valid for this instruction.");
        }
        c.select(reference);
        c.event("document.released", reference);
        Element amount = Util.child(instruction, "amount");
        return Soap.respond(rq, NS, "acc", "ReleaseEscrow", out -> {
            Soap.add(out, "reference", reference);
            Soap.add(out, "status", "released");
            Soap.add(out, "beneficiary", Util.childText(instruction, "beneficiary"));
            Soap.add(out, "amount", amount == null ? "" : amount.getTextContent())
                    .setAttribute("currency", amount == null ? "GBP" : amount.getAttribute("currency"));
            Soap.add(out, "releasedAt", Util.now());
        });
    }
}
