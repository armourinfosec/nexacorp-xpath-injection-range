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
 * CustomerAccounts SOAP service, GetInvoiceTotal (soap.accounts_invoice_total): the total of a customer's invoices
 * in one status, for the ERP integration.
 */
public final class InvoiceTotal {
    public static final String NS = "urn:nexacorp:accounts:2022";
    static final Pattern CUSTOMER_ID = Pattern.compile("C-\\d{5}");
    static final Set<String> STATUSES = Set.of("paid", "open", "overdue");

    private InvoiceTotal() {
    }

    public static Map<String, Object> invoiceTotal(Call c) throws Exception {
        return Soap.handle(c, Set.of(NS), "GetInvoiceTotal", InvoiceTotal::run);
    }

    static Map<String, Object> run(Call c, Soap.Request rq) {
        String customer = Soap.text(rq.operation(), NS, "customerId");
        String status = Soap.text(rq.operation(), NS, "status");
        if (!CUSTOMER_ID.matcher(customer).matches()) {
            throw Soap.Fault.client("customerId is a customer id such as C-20402.");
        }
        if (status.isEmpty() || status.length() > 512) {
            throw Soap.Fault.client("status is required.");
        }
        Element row = Xpath.element(c.doc(), "/crm/customers/customer[@id=$id]", Map.of("id", customer));
        if (row == null) {
            throw Soap.Fault.client("No customer has that id.");
        }
        Total total = c.secure() ? secureTotal(c, customer, status) : vulnerableTotal(c, customer, status);
        c.select(customer);
        Element billing = Util.child(row, "billing");
        String currency = billing == null ? "GBP" : billing.getAttribute("currency");
        return Soap.respond(rq, NS, "acc", "GetInvoiceTotal", out -> {
            Soap.add(out, "customerId", customer);
            Soap.add(out, "status", status);
            Soap.add(out, "invoiceCount", String.valueOf(total.count()));
            Soap.add(out, "total", total.amount().toPlainString()).setAttribute("currency", currency);
        });
    }

    record Total(int count, BigDecimal amount) {
    }

    // @region vulnerable
    // Root cause: the status is concatenated into a location path whose nodes are then parsed as amounts, and the
    // fault handler copies the value it could not convert into the SOAP fault's detail.
    static Total vulnerableTotal(Call c, String customer, String status) {
        String expr = "/crm/customers/customer[@id='" + customer + "']/billing/invoices/invoice[@status='" + status
                + "']/@amount";
        c.expression(expr);
        List<Node> amounts;
        try {
            amounts = Util.nodes((NodeList) c.xpath().evaluate(expr, c.doc(), XPathConstants.NODESET));
        } catch (XPathExpressionException e) {
            Throwable cause = e.getCause() != null ? e.getCause() : e;
            throw Soap.Fault.server("Invoice total could not be calculated.", d -> {
                Element f = Soap.addNs(d, NS, "acc", "QueryFault", null);
                Soap.addNs(f, NS, "acc", "exception", cause.getClass().getName());
                Soap.addNs(f, NS, "acc", "message", String.valueOf(cause.getMessage()));
            });
        }
        BigDecimal sum = BigDecimal.ZERO;
        for (Node n : amounts) {
            String value = n.getNodeValue() != null ? n.getNodeValue() : n.getTextContent();
            try {
                sum = sum.add(new BigDecimal(value.trim()));
            } catch (NumberFormatException e) {
                throw Soap.Fault.server("Invoice total could not be calculated.", d -> {
                    Element f = Soap.addNs(d, NS, "acc", "AmountConversionFault", null);
                    Soap.addNs(f, NS, "acc", "value", value);
                    Soap.addNs(f, NS, "acc", "exception", "java.lang.NumberFormatException");
                    Soap.addNs(f, NS, "acc", "message", String.valueOf(e.getMessage()));
                });
            }
        }
        return new Total(amounts.size(), sum);
    }
    // @endregion

    // @region secure
    // Defence: the status must be one of the documented values and is bound with the id as $id and $status; a value
    // that cannot be read gives a generic fault without detail.
    static Total secureTotal(Call c, String customer, String status) {
        if (!STATUSES.contains(status)) {
            throw Soap.Fault.client("status is paid, open or overdue.");
        }
        String expr = "/crm/customers/customer[@id=$id]/billing/invoices/invoice[@status=$status]";
        c.expression(expr);
        BigDecimal sum = BigDecimal.ZERO;
        List<Element> invoices = Xpath.elements(c.doc(), expr, Map.of("id", customer, "status", status));
        for (Element invoice : invoices) {
            try {
                sum = sum.add(new BigDecimal(invoice.getAttribute("amount")));
            } catch (NumberFormatException e) {
                throw Soap.Fault.server("Invoice total could not be calculated.", null);
            }
        }
        return new Total(invoices.size(), sum);
    }
    // @endregion
}
