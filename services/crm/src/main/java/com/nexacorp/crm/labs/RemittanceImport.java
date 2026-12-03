package com.nexacorp.crm.labs;

import com.nexacorp.crm.Call;
import com.nexacorp.crm.OpError;
import com.nexacorp.crm.Util;
import com.nexacorp.crm.XmlParser;
import com.nexacorp.crm.Xpath;
import java.io.IOException;
import java.math.BigDecimal;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.regex.Pattern;
import javax.xml.xpath.XPathConstants;
import javax.xml.xpath.XPathExpressionException;
import org.w3c.dom.Document;
import org.w3c.dom.Element;
import org.w3c.dom.NodeList;

/**
 * Partner GraphQL remittance import (PLAN §14) on /partners/graphql: importRemittance(file) (gql.import_remittance)
 * checks a remittance advice from a partner's finance system before the payment is sent. The file is an XML document
 * (the XMLDocument scalar): a remittance root with the payer's account, the payment and one line per invoice paid.
 * Each line is matched to the partner's invoice and to the remittances already on file that cover the same invoice
 * (at most three a line, oldest first), so a finance system does not pay an invoice twice. The import screens the
 * file's text before it is parsed (both builds), the parser is the hardened one (no DTD, no external entities) and
 * invoice numbers are at most 40 characters. The API gateway screens the query text (graphql/partners.hard-crm.json).
 */
public final class RemittanceImport {
    static final int MAX_FILE = 16 * 1024;
    static final int MAX_LINES = 20;
    static final int MAX_INVOICE = 40;
    static final int MAX_EARLIER = 3;
    static final List<String> SCREENED = List.of("'", "|", "//", " or ", " and ", "<!");
    static final Pattern INVOICE = Pattern.compile("INV-\\d{2}-\\d{4}");
    static final String BOUND = "/crm/remittances/remittance[@payer=$payer and line/@invoice=$invoice]";
    static final String OWN_INVOICE = "/crm/customers/customer[@id=$id]/billing/invoices/invoice[@number=$invoice]";
    static final String CHECK_FAILED = "The remittance could not be checked.";

    private RemittanceImport() {
    }

    public static Map<String, Object> check(Call c) {
        Element account = Gql.partnerAccount(c);
        String customer = Gql.customerOf(account);
        Object raw = c.graphqlArgs().get("file");
        if (!(raw instanceof String text) || text.isBlank()) {
            throw new OpError("validation", "file is a remittance advice: an XML document with a remittance root.");
        }
        if (text.length() > MAX_FILE) {
            throw new OpError("validation", "The file is larger than 16 KB.");
        }
        String lower = text.toLowerCase(Locale.ROOT);
        for (String screened : SCREENED) {
            if (lower.contains(screened)) {
                throw new OpError("validation", "The file contains text the import does not accept.");
            }
        }
        Document file;
        try {
            file = XmlParser.parse(text.getBytes(StandardCharsets.UTF_8));
        } catch (IOException e) {
            throw new OpError("validation", "The file is not a well-formed XML document.");
        }
        Element root = file.getDocumentElement();
        Element payer = Util.child(root, "payer");
        List<Element> lines = Util.children(root, "line");
        if (!"remittance".equals(root.getTagName()) || payer == null || lines.isEmpty()) {
            throw new OpError("validation", "A remittance has a remittance root, a payer element and at least one "
                    + "line element.");
        }
        String number = Util.childText(account, "number");
        if (!number.equals(payer.getAttribute("account"))) {
            throw new OpError("forbidden", "The remittance's payer account is not your account (" + number + ").");
        }
        if (lines.size() > MAX_LINES) {
            throw new OpError("validation", "A remittance has at most 20 lines.");
        }
        String currency = InvoiceSummary.currency(c, customer);
        List<Map<String, Object>> out = new ArrayList<>();
        for (Element line : lines) {
            String invoice = line.getAttribute("invoice").trim();
            if (invoice.isEmpty() || invoice.length() > MAX_INVOICE) {
                throw new OpError("validation", "Each line has an invoice attribute of at most 40 characters.");
            }
            List<Element> earlier;
            try {
                earlier = c.secure() ? secureEarlier(c, customer, invoice) : vulnerableEarlier(c, customer, invoice);
            } catch (XPathExpressionException e) {
                throw new OpError("internal", CHECK_FAILED);
            }
            out.add(line(c, customer, currency, line, invoice, earlier));
        }
        Element payment = Util.child(root, "payment");
        Map<String, Object> result = new LinkedHashMap<>();
        result.put("payer", number);
        result.put("paymentReference", payment == null ? null : Util.blankToNull(payment.getAttribute("reference")));
        result.put("lines", out);
        c.select(customer);
        return Gql.data(result);
    }

    // @region vulnerable
    // Root cause: the invoice number of each line is pasted into the duplicate check's predicate. The screen reads
    // the file's text before the XML parser decodes character references, so &#39; arrives here as a quote.
    static List<Element> vulnerableEarlier(Call c, String customer, String invoice) throws XPathExpressionException {
        String expr = "/crm/remittances/remittance[@payer='" + customer + "' and line/@invoice='" + invoice + "']";
        c.expression(expr);
        return Util.elements((NodeList) c.xpath().evaluate(expr, c.doc(), XPathConstants.NODESET));
    }
    // @endregion

    // @region secure
    // Defence: a line's invoice must be an invoice number (INV-26-1813); it is bound as $invoice with the payer as
    // $payer, and only remittance elements are returned.
    static List<Element> secureEarlier(Call c, String customer, String invoice) throws XPathExpressionException {
        c.expression(BOUND);
        if (!INVOICE.matcher(invoice).matches()) {
            return List.of();
        }
        return Util.elements((NodeList) c.xpath(Map.of("payer", customer, "invoice", invoice))
                .evaluate(BOUND, c.doc(), XPathConstants.NODESET));
    }
    // @endregion

    static Map<String, Object> line(Call c, String customer, String currency, Element line, String invoice,
                                    List<Element> earlier) {
        Map<String, Object> m = new LinkedHashMap<>();
        m.put("invoice", invoice);
        m.put("amount", Util.number(line.getAttribute("amount")) instanceof Number n ? n.doubleValue() : null);
        Element own = Xpath.element(c.doc(), OWN_INVOICE, Map.of("id", customer, "invoice", invoice));
        m.put("invoiceStatus", own == null ? "UNKNOWN" : own.getAttribute("status").toUpperCase(Locale.ROOT));
        m.put("invoiceAmount", own == null ? null : new BigDecimal(own.getAttribute("amount")).doubleValue());
        m.put("currency", currency);
        List<Map<String, Object>> rows = new ArrayList<>();
        for (Element remittance : earlier) {
            if (!"remittance".equals(remittance.getTagName()) || rows.size() == MAX_EARLIER) {
                continue;
            }
            c.select(remittance.getAttribute("id"));
            rows.add(remittance(c, remittance));
        }
        m.put("earlierRemittances", rows);
        return m;
    }

    static Map<String, Object> remittance(Call c, Element r) {
        Map<String, Object> m = new LinkedHashMap<>();
        m.put("id", r.getAttribute("id"));
        m.put("received", r.getAttribute("received"));
        Element payer = Xpath.element(c.doc(), "/crm/customers/customer[@id=$id]", Map.of("id", r.getAttribute("payer")));
        m.put("payer", payer == null ? r.getAttribute("payer") : Util.childText(payer, "name"));
        m.put("amount", new BigDecimal(r.getAttribute("amount")).doubleValue());
        m.put("currency", r.getAttribute("currency"));
        m.put("reference", Util.childText(r, "reference"));
        Element bank = Util.child(r, "bank");
        m.put("payerBank", bank == null ? null : bank.getTextContent().trim() + ", " + bank.getAttribute("sort-code")
                + ", " + bank.getAttribute("account"));
        List<String> invoices = new ArrayList<>();
        for (Element l : Util.children(r, "line")) {
            invoices.add(l.getAttribute("invoice"));
        }
        m.put("invoices", invoices);
        m.put("note", Util.blankToNull(Util.childText(r, "note")));
        return m;
    }
}
