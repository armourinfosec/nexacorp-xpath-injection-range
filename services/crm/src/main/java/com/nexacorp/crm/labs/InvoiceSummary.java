package com.nexacorp.crm.labs;

import com.nexacorp.crm.Call;
import com.nexacorp.crm.OpError;
import com.nexacorp.crm.Util;
import com.nexacorp.crm.Xpath;
import java.math.BigDecimal;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.regex.Pattern;
import javax.xml.xpath.XPathConstants;
import javax.xml.xpath.XPathExpressionException;
import org.w3c.dom.Element;
import org.w3c.dom.Node;
import org.w3c.dom.NodeList;

/**
 * Partner GraphQL invoices (gql.partner_invoices, Query.invoices) and the invoice summary (gql.invoice_summary,
 * Query.invoiceSummary) on /partners/graphql. The summary feeds the account managers' console and is not in the
 * partner onboarding pack; partners may read their own account's figures.
 */
public final class InvoiceSummary {
    static final Set<String> STATUSES = Set.of("PAID", "OPEN", "OVERDUE");
    static final Pattern PERIOD = Pattern.compile("\\d{4}(-\\d{2})?");
    static final String FAILED = "The invoice summary could not be calculated.";

    private InvoiceSummary() {
    }

    public static Map<String, Object> invoices(Call c) {
        String customer = Gql.customerOf(Gql.partnerAccount(c));
        String status = Gql.arg(c, "status");
        if (!status.isEmpty() && !STATUSES.contains(status)) {
            throw new OpError("validation", "status is PAID, OPEN or OVERDUE.");
        }
        String expr = "/crm/customers/customer[@id=$id]/billing/invoices/invoice"
                + (status.isEmpty() ? "" : "[@status=$status]");
        c.expression(expr);
        String currency = currency(c, customer);
        List<Map<String, Object>> out = new ArrayList<>();
        for (Element invoice : Xpath.elements(c.doc(), expr,
                Map.of("id", customer, "status", status.toLowerCase(Locale.ROOT)))) {
            Map<String, Object> m = new LinkedHashMap<>();
            m.put("number", invoice.getAttribute("number"));
            m.put("issued", invoice.getAttribute("issued"));
            m.put("amount", new BigDecimal(invoice.getAttribute("amount")).doubleValue());
            m.put("currency", currency);
            m.put("status", invoice.getAttribute("status").toUpperCase(Locale.ROOT));
            out.add(m);
        }
        c.select(customer);
        return Gql.data(out);
    }

    public static Map<String, Object> summary(Call c) {
        String own = Gql.customerOf(Gql.partnerAccount(c));
        String customer = Gql.arg(c, "customer").trim();
        String period = Gql.arg(c, "period");
        if (!customer.equals(own)) {
            throw new OpError("forbidden", "You can only see your own account's figures.");
        }
        if (period.isBlank()) {
            throw new OpError("validation", "period is a year (2026) or a month (2026-10).");
        }
        Total total = c.secure() ? secureTotal(c, customer, period) : vulnerableTotal(c, customer, period);
        c.select(customer);
        Map<String, Object> m = new LinkedHashMap<>();
        m.put("customer", customer);
        m.put("period", period);
        m.put("invoiceCount", total.count());
        m.put("total", total.amount().doubleValue());
        m.put("currency", currency(c, customer));
        return Gql.data(m);
    }

    static String currency(Call c, String customer) {
        Element billing = Xpath.element(c.doc(), "/crm/customers/customer[@id=$id]/billing", Map.of("id", customer));
        return billing == null || billing.getAttribute("currency").isEmpty() ? "GBP" : billing.getAttribute("currency");
    }

    record Total(int count, BigDecimal amount) {
    }

    // @region vulnerable
    // Root cause: the period is concatenated into a location path whose nodes are parsed as numbers, and the error
    // handler sends the raw exception, with the expression, to the client (GraphQL extensions.detail).
    static Total vulnerableTotal(Call c, String customer, String period) {
        String expr = "/crm/customers/customer[@id='" + customer + "']/billing/invoices/invoice[starts-with(@issued,'"
                + period + "')]/@amount";
        c.expression(expr);
        try {
            List<Node> amounts = Util.nodes((NodeList) c.xpath().evaluate(expr, c.doc(), XPathConstants.NODESET));
            BigDecimal sum = BigDecimal.ZERO;
            for (Node n : amounts) {
                sum = sum.add(BigDecimal.valueOf(Double.parseDouble(n.getTextContent().trim())));
            }
            return new Total(amounts.size(), sum);
        } catch (XPathExpressionException | NumberFormatException e) {
            String detail = e + (e.getCause() != null ? "\nCaused by: " + e.getCause() : "")
                    + "\n    while evaluating: " + expr;
            throw new OpError("internal_server_error", FAILED, detail);
        }
    }
    // @endregion

    // @region secure
    // Defence: the period must be a year or a month and is bound with the customer id as $id and $period; an
    // amount that cannot be read gives a generic error without detail.
    static Total secureTotal(Call c, String customer, String period) {
        if (!PERIOD.matcher(period).matches()) {
            throw new OpError("validation", "period is a year (2026) or a month (2026-10).");
        }
        String expr = "/crm/customers/customer[@id=$id]/billing/invoices/invoice[starts-with(@issued,$period)]";
        c.expression(expr);
        List<Element> invoices = Xpath.elements(c.doc(), expr, Map.of("id", customer, "period", period));
        BigDecimal sum = BigDecimal.ZERO;
        for (Element invoice : invoices) {
            try {
                sum = sum.add(new BigDecimal(invoice.getAttribute("amount")));
            } catch (NumberFormatException e) {
                throw new OpError("internal_server_error", FAILED);
            }
        }
        return new Total(invoices.size(), sum);
    }
    // @endregion
}
