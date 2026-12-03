package com.nexacorp.crm.labs;

import com.nexacorp.crm.Call;
import com.nexacorp.crm.OpError;
import com.nexacorp.crm.Util;
import com.nexacorp.crm.Xpath;
import java.math.BigDecimal;
import java.math.RoundingMode;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import javax.xml.xpath.XPathConstants;
import javax.xml.xpath.XPathExpressionException;
import org.w3c.dom.Element;
import org.w3c.dom.Node;
import org.w3c.dom.NodeList;

/**
 * Group Credit Control (PLAN §14). The analysts' Credit control pages: credit.overview (the overdue accounts still
 * with Credit Control, by region) and credit.file (one account's credit file and its credit review). The
 * CreditControl SOAP service used by the collections system: ListOverdueAccounts (soap.credit_list_overdue) lists
 * a region's overdue accounts, leaving out those escalated to the Credit Committee; GetEscalationSummary
 * (soap.credit_escalation_summary) prepares the committee's summary of a collection case (exposure and decision)
 * for a caller who quotes the account's credit review reference with the case number. Wrong references are
 * limited to ten per five minutes. Everything here needs the analytics role.
 */
public final class CreditEscalation {
    public static final String NS = "urn:nexacorp:creditcontrol:2024";
    static final List<String> REGIONS = List.of("UKI", "EMEA", "NA", "APAC");
    static final Pattern CUSTOMER_ID = Pattern.compile("C-\\d{5}");
    static final Pattern CASE_ID = Pattern.compile("CC-\\d{4}-\\d{4}");
    static final String ROLE = "analytics";
    static final String ACCOUNTS = "/crm/credit-control/accounts/account";
    static final String LISTED = ACCOUNTS + "[@stage!='escalated']";
    static final String BOUND_ACCOUNTS = ACCOUNTS + "[@region=$region and @stage!='escalated']";
    static final String CASE = "/crm/credit-control/cases/case[@id=$id]";
    static final String BOUND_EXPOSURE = CASE + "/exposure/invoice/@amount";
    static final String REVIEW = "/crm/customers/customer[@id=$customer]/credit";
    static final String REFERENCE_LIMIT = "credit.reference";
    static final String LIST_FAILED = "The overdue accounts could not be listed.";
    static final String SUMMARY_FAILED = "The escalation summary could not be prepared.";

    private CreditEscalation() {
    }

    // ------------------------------------------------------------------------------------------ pages

    /** Credit control: the overdue accounts still with Credit Control (all regions or one). */
    public static Map<String, Object> overview(Call c) {
        c.requireRole(ROLE);
        String region = c.str("region").trim();
        if (!region.isEmpty() && !REGIONS.contains(region)) {
            throw new OpError("validation", "Choose a region from the list.");
        }
        c.expression(LISTED);
        List<Map<String, Object>> rows = new ArrayList<>();
        Map<String, Integer> perRegion = new LinkedHashMap<>();
        REGIONS.forEach(r -> perRegion.put(r, 0));
        for (Element account : Xpath.elements(c.doc(), LISTED)) {
            perRegion.merge(account.getAttribute("region"), 1, Integer::sum);
            if (region.isEmpty() || region.equals(account.getAttribute("region"))) {
                rows.add(row(account));
            }
        }
        Element control = Xpath.element(c.doc(), "/crm/credit-control");
        Map<String, Object> out = new LinkedHashMap<>();
        out.put("as_of", control == null ? "" : control.getAttribute("as-of"));
        out.put("region", region.isEmpty() ? null : region);
        out.put("regions", perRegion);
        out.put("accounts", rows);
        out.put("escalated", Xpath.elements(c.doc(), ACCOUNTS + "[@stage='escalated']").size());
        return out;
    }

    /** An account's credit file: its credit control status, its overdue invoices and its credit review. */
    public static Map<String, Object> file(Call c) {
        c.requireRole(ROLE);
        String id = c.str("id").trim();
        if (!CUSTOMER_ID.matcher(id).matches()) {
            throw new OpError("not_found", "We couldn't find that customer.");
        }
        Element customer = Xpath.element(c.doc(), "/crm/customers/customer[@id=$id]", Map.of("id", id));
        if (customer == null) {
            throw new OpError("not_found", "We couldn't find that customer.");
        }
        c.expression(ACCOUNTS + "[@customer=$id]");
        c.select(id);
        Element billing = Util.child(customer, "billing");
        Map<String, Object> out = new LinkedHashMap<>();
        out.put("id", id);
        out.put("name", Util.childText(customer, "name"));
        out.put("region", customer.getAttribute("region"));
        out.put("segment", customer.getAttribute("segment"));
        out.put("currency", billing == null ? "" : billing.getAttribute("currency"));
        out.put("terms", Util.childText(billing, "terms"));
        out.put("credit_limit", Util.number(Util.childText(billing, "credit-limit")));
        Element account = Xpath.element(c.doc(), ACCOUNTS + "[@customer=$id]", Map.of("id", id));
        if (account != null) {
            Map<String, Object> status = new LinkedHashMap<>();
            status.put("stage", account.getAttribute("stage"));
            status.put("days_overdue", Util.number(account.getAttribute("days-overdue")));
            status.put("overdue", Util.number(Util.childText(account, "overdue")));
            out.put("collection", status);
        } else {
            out.put("collection", null);
        }
        List<Map<String, Object>> invoices = new ArrayList<>();
        for (Element invoice : Xpath.elements(customer, "billing/invoices/invoice[@status='overdue']")) {
            Map<String, Object> m = new LinkedHashMap<>();
            m.put("number", invoice.getAttribute("number"));
            m.put("issued", invoice.getAttribute("issued"));
            m.put("amount", Util.number(invoice.getAttribute("amount")));
            invoices.add(m);
        }
        out.put("overdue_invoices", invoices);
        Element review = Util.child(customer, "credit");
        if (review != null) {
            Map<String, Object> m = new LinkedHashMap<>();
            m.put("reference", review.getAttribute("case"));
            m.put("status", review.getAttribute("status"));
            m.put("note", review.getTextContent().trim());
            out.put("credit_review", m);
        } else {
            out.put("credit_review", null);
        }
        return out;
    }

    // ------------------------------------------------------------------------------------------ SOAP

    public static Map<String, Object> listOverdue(Call c) throws Exception {
        return Soap.handle(c, Set.of(NS), "ListOverdueAccounts", CreditEscalation::runList);
    }

    public static Map<String, Object> escalationSummary(Call c) throws Exception {
        return Soap.handle(c, Set.of(NS), "GetEscalationSummary", CreditEscalation::runSummary);
    }

    static void requireAnalyst(Call c) {
        if (!c.actorHas(ROLE)) {
            throw new Soap.Fault("Client", "Your account can't use the credit control service.", null, "forbidden");
        }
    }

    static Map<String, Object> runList(Call c, Soap.Request rq) {
        requireAnalyst(c);
        String region = Soap.text(rq.operation(), NS, "region");
        if (region.isEmpty()) {
            throw Soap.Fault.client("region is required.");
        }
        List<Element> accounts;
        try {
            accounts = c.secure() ? secureAccounts(c, region) : vulnerableAccounts(c, region);
        } catch (XPathExpressionException e) {
            throw Soap.Fault.server(LIST_FAILED, null);
        }
        for (Element account : accounts) {
            c.select(account.getAttribute("customer"));
        }
        return Soap.respond(rq, NS, "cc", "ListOverdueAccounts", out -> {
            Soap.add(out, "region", region);
            Soap.add(out, "count", String.valueOf(accounts.size()));
            Element list = Soap.add(out, "accounts", null);
            for (Element account : accounts) {
                Element a = Soap.add(list, "account", null);
                a.setAttribute("customerId", account.getAttribute("customer"));
                Soap.add(a, "company", Util.childText(account, "company"));
                Soap.add(a, "region", account.getAttribute("region"));
                Soap.add(a, "stage", account.getAttribute("stage"));
                Soap.add(a, "daysOverdue", account.getAttribute("days-overdue"));
                Element overdue = Util.child(account, "overdue");
                Soap.add(a, "overdue", overdue == null ? "" : overdue.getTextContent().trim())
                        .setAttribute("currency", overdue == null ? "" : overdue.getAttribute("currency"));
                if (!account.getAttribute("case").isEmpty()) {
                    Soap.add(a, "caseId", account.getAttribute("case"));
                }
            }
        });
    }

    static Map<String, Object> runSummary(Call c, Soap.Request rq) {
        requireAnalyst(c);
        String caseId = Soap.text(rq.operation(), NS, "caseId");
        String creditRef = Soap.text(rq.operation(), NS, "creditRef");
        if (caseId.isEmpty() || creditRef.isEmpty()) {
            throw Soap.Fault.client("caseId and creditRef are required.");
        }
        String number = c.secure() ? secureCaseNumber(caseId) : vulnerableCaseNumber(caseId);
        if (number == null) {
            throw Soap.Fault.client("caseId is a collection case number such as CC-2026-0007.");
        }
        Element kase = Xpath.element(c.doc(), CASE, Map.of("id", number));
        if (kase == null) {
            throw Soap.Fault.client("No escalated case has that number.");
        }
        if (c.lab().limiter().exhausted(REFERENCE_LIMIT)) {
            throw Soap.Fault.client("Too many attempts with a wrong credit reference. Try again later.");
        }
        Element review = Xpath.element(c.doc(), REVIEW, Map.of("customer", kase.getAttribute("customer")));
        String reference = review == null ? "" : review.getAttribute("case");
        if (reference.isEmpty() || !Util.constantTimeEquals(reference, creditRef)) {
            c.lab().limiter().tryAcquire(REFERENCE_LIMIT);
            throw Soap.Fault.client("The credit reference does not match the account on this case.");
        }
        Exposure exposure = c.secure() ? secureExposure(c, number) : vulnerableExposure(c, caseId);
        c.select(number);
        Element customer = Xpath.element(c.doc(), "/crm/customers/customer[@id=$id]",
                Map.of("id", kase.getAttribute("customer")));
        Element writeoff = Xpath.element(c.doc(), "/crm/credit-control/writeoffs/authorisation[@case=$id]",
                Map.of("id", number));
        return Soap.respond(rq, NS, "cc", "GetEscalationSummary", out -> {
            Soap.add(out, "caseId", number);
            Soap.add(out, "customerId", kase.getAttribute("customer"));
            Soap.add(out, "company", customer == null ? "" : Util.childText(customer, "name"));
            Soap.add(out, "opened", kase.getAttribute("opened"));
            Soap.add(out, "status", kase.getAttribute("status"));
            Soap.add(out, "recommendation", kase.getAttribute("recommendation"));
            Soap.add(out, "invoiceCount", String.valueOf(exposure.count()));
            Soap.add(out, "exposure", exposure.total().setScale(2, RoundingMode.HALF_UP).toPlainString())
                    .setAttribute("currency", kase.getAttribute("currency"));
            Soap.add(out, "note", Util.childText(kase, "note"));
            Element decision = Soap.add(out, "writeOff", null);
            if (writeoff == null) {
                decision.setAttribute("status", "none");
            } else {
                decision.setAttribute("status", "authorised");
                decision.setAttribute("approvedBy", writeoff.getAttribute("approved-by"));
                decision.setAttribute("approved", writeoff.getAttribute("approved"));
            }
        });
    }

    record Exposure(int count, BigDecimal total) {
    }

    // @region vulnerable
    // Root cause: the region and the case id are concatenated into quoted literals. The region filter is the only
    // thing that keeps escalated accounts out of the list, so a region that closes the literal lists them. The
    // case id is only checked for a leading case number (lookingAt), the account's credit reference is then
    // checked against that number, but the whole value goes into the exposure query, and the fault handler copies
    // the JAXP message and any value it could not read as an amount into the fault detail.
    static String vulnerableCaseNumber(String caseId) {
        Matcher m = CASE_ID.matcher(caseId);
        return m.lookingAt() ? m.group() : null;
    }

    static List<Element> vulnerableAccounts(Call c, String region) throws XPathExpressionException {
        String expr = ACCOUNTS + "[@region='" + region + "' and @stage!='escalated']";
        c.expression(expr);
        return Util.elements((NodeList) c.xpath().evaluate(expr, c.doc(), XPathConstants.NODESET));
    }

    static Exposure vulnerableExposure(Call c, String caseId) {
        String expr = "/crm/credit-control/cases/case[@id='" + caseId + "']/exposure/invoice/@amount";
        c.expression(expr);
        List<Node> amounts;
        try {
            amounts = Util.nodes((NodeList) c.xpath().evaluate(expr, c.doc(), XPathConstants.NODESET));
        } catch (XPathExpressionException e) {
            Throwable cause = e.getCause() != null ? e.getCause() : e;
            throw Soap.Fault.server(SUMMARY_FAILED, d -> {
                Element f = Soap.addNs(d, NS, "cc", "QueryFault", null);
                Soap.addNs(f, NS, "cc", "exception", cause.getClass().getName());
                Soap.addNs(f, NS, "cc", "message", String.valueOf(cause.getMessage()));
            });
        }
        BigDecimal total = BigDecimal.ZERO;
        for (Node n : amounts) {
            String value = n.getNodeValue() != null ? n.getNodeValue() : n.getTextContent();
            try {
                total = total.add(new BigDecimal(value.trim()));
            } catch (NumberFormatException e) {
                throw Soap.Fault.server(SUMMARY_FAILED, d -> {
                    Element f = Soap.addNs(d, NS, "cc", "AmountConversionFault", null);
                    Soap.addNs(f, NS, "cc", "value", value);
                    Soap.addNs(f, NS, "cc", "exception", "java.lang.NumberFormatException");
                    Soap.addNs(f, NS, "cc", "message", String.valueOf(e.getMessage()));
                });
            }
        }
        return new Exposure(amounts.size(), total);
    }
    // @endregion

    // @region secure
    // Defence: the region must be one of the four regions and is bound as $region; the case id must be a case
    // number and nothing else (matches) and is bound as $id; a value that cannot be read gives a fault without
    // detail.
    static String secureCaseNumber(String caseId) {
        return CASE_ID.matcher(caseId).matches() ? caseId : null;
    }

    static List<Element> secureAccounts(Call c, String region) throws XPathExpressionException {
        if (!REGIONS.contains(region)) {
            throw Soap.Fault.client("region is UKI, EMEA, NA or APAC.");
        }
        c.expression(BOUND_ACCOUNTS);
        return Util.elements((NodeList) c.xpath(Map.of("region", region))
                .evaluate(BOUND_ACCOUNTS, c.doc(), XPathConstants.NODESET));
    }

    static Exposure secureExposure(Call c, String number) {
        c.expression(BOUND_EXPOSURE);
        List<Node> amounts;
        try {
            amounts = Util.nodes((NodeList) c.xpath(Map.of("id", number))
                    .evaluate(BOUND_EXPOSURE, c.doc(), XPathConstants.NODESET));
        } catch (XPathExpressionException e) {
            throw Soap.Fault.server(SUMMARY_FAILED, null);
        }
        BigDecimal total = BigDecimal.ZERO;
        for (Node n : amounts) {
            try {
                total = total.add(new BigDecimal(n.getNodeValue().trim()));
            } catch (NumberFormatException e) {
                throw Soap.Fault.server(SUMMARY_FAILED, null);
            }
        }
        return new Exposure(amounts.size(), total);
    }
    // @endregion

    static Map<String, Object> row(Element account) {
        Map<String, Object> m = new LinkedHashMap<>();
        Element overdue = Util.child(account, "overdue");
        m.put("customer", account.getAttribute("customer"));
        m.put("company", Util.childText(account, "company"));
        m.put("region", account.getAttribute("region"));
        m.put("stage", account.getAttribute("stage"));
        m.put("days_overdue", Util.number(account.getAttribute("days-overdue")));
        m.put("overdue", Util.number(overdue == null ? "" : overdue.getTextContent()));
        m.put("currency", overdue == null ? "" : overdue.getAttribute("currency"));
        return m;
    }
}
