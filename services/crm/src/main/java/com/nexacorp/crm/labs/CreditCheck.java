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
import java.util.regex.Pattern;
import javax.xml.xpath.XPathConstants;
import javax.xml.xpath.XPathExpressionException;
import org.w3c.dom.Element;
import org.w3c.dom.NodeList;

/**
 * Partner GraphQL trade credit (PLAN §14) on /partners/graphql. creditCheck(amount) (gql.credit_check) tells a
 * partner's ordering system whether an order of that amount fits within the account's available trade credit (the
 * credit limit less the open and overdue invoices): true or false, and false whenever the check cannot be made.
 * Amounts may use spaces as thousands separators (2 500.00). creditNotes (gql.credit_notes) lists the account's
 * credit notes, and fileClaim(creditNote, claimCode) (gql.file_claim) claims an available or approved credit note
 * against the next invoice with the claim code from its letter (ten attempts per five minutes). The API gateway
 * allows creditCheck 3 requests a minute and 10 uses per operation (graphql/partners.hard-crm.json).
 */
public final class CreditCheck {
    static final int MAX_AMOUNT = 96;
    static final Pattern AMOUNT_START = Pattern.compile("\\d+(\\.\\d{1,2})?");
    static final Pattern AMOUNT = Pattern.compile("\\d{1,9}(\\.\\d{1,2})?");
    static final Pattern NOTE_ID = Pattern.compile("CN-\\d{4}-\\d{4}");
    static final Pattern CLAIM_CODE = Pattern.compile("[A-HJ-NP-Z2-9]{10}");
    static final String SEPARATORS = "[ \\u00a0\\u202f]";
    static final String AVAILABLE = "credit-limit - sum(invoices/invoice[@status='open' or @status='overdue']/@amount)";
    static final String BOUND = "/crm/customers/customer[@id=$id]/billing[" + AVAILABLE + " >= number($amount)]";
    static final String NOTES = "/crm/customers/customer[@id=$id]/billing/credit-notes/note";
    static final String NOTE = NOTES + "[@id=$note]";
    static final String BAD_AMOUNT = "amount is the order value in your account's currency, such as 2500.00.";
    static final String BAD_CODE = "A claim code is 10 characters: capital letters and digits, without I, O, 0 or 1.";

    private CreditCheck() {
    }

    public static Map<String, Object> check(Call c) {
        String customer = Gql.customerOf(Gql.partnerAccount(c));
        String amount = Gql.arg(c, "amount").replaceAll(SEPARATORS, "");
        if (amount.isEmpty()) {
            throw new OpError("validation", BAD_AMOUNT);
        }
        if (amount.length() > MAX_AMOUNT) {
            throw new OpError("validation", "amount is too long.");
        }
        boolean fits = c.secure() ? secureFits(c, customer, amount) : vulnerableFits(c, customer, amount);
        c.select(customer);
        return Gql.data(fits);
    }

    // @region vulnerable
    // Root cause: the amount is checked only for a leading number (lookingAt, not matches) and is then pasted into
    // the comparison as it is. Anything after the number is evaluated as XPath; the answer is one bit, and an
    // expression that fails answers false.
    static boolean vulnerableFits(Call c, String customer, String amount) {
        if (!AMOUNT_START.matcher(amount).lookingAt()) {
            throw new OpError("validation", BAD_AMOUNT);
        }
        String expr = "/crm/customers/customer[@id='" + customer + "']/billing[" + AVAILABLE + " >= " + amount + "]";
        c.expression(expr);
        try {
            return ((NodeList) c.xpath().evaluate(expr, c.doc(), XPathConstants.NODESET)).getLength() > 0;
        } catch (XPathExpressionException e) {
            c.errorKind("query_error");
            return false;
        }
    }
    // @endregion

    // @region secure
    // Defence: the whole amount must be a number of up to nine digits and two decimals, and it is bound as $amount
    // with the customer as $id.
    static boolean secureFits(Call c, String customer, String amount) {
        if (!AMOUNT.matcher(amount).matches()) {
            throw new OpError("validation", BAD_AMOUNT);
        }
        c.expression(BOUND);
        return Xpath.element(c.doc(), BOUND, Map.of("id", customer, "amount", amount)) != null;
    }
    // @endregion

    /** creditNotes: the account's credit notes, oldest first (the same in both builds). */
    public static Map<String, Object> notes(Call c) {
        String customer = Gql.customerOf(Gql.partnerAccount(c));
        String currency = InvoiceSummary.currency(c, customer);
        c.expression(NOTES);
        List<Map<String, Object>> out = new ArrayList<>();
        for (Element note : Xpath.elements(c.doc(), NOTES, Map.of("id", customer))) {
            out.add(note(note, currency));
        }
        c.select(customer);
        return Gql.data(out);
    }

    /** fileClaim: the same in both builds (formats, rate limit, own notes only, constant-time code check). */
    public static Map<String, Object> claim(Call c) {
        String customer = Gql.customerOf(Gql.partnerAccount(c));
        String id = Gql.arg(c, "creditNote").trim();
        String code = Gql.arg(c, "claimCode").trim();
        if (!NOTE_ID.matcher(id).matches()) {
            throw new OpError("validation", "creditNote is a credit note number such as CN-2026-0352.");
        }
        if (!CLAIM_CODE.matcher(code).matches()) {
            throw new OpError("validation", BAD_CODE);
        }
        if (!c.lab().limiter().tryAcquire("claim:" + customer)) {
            throw new OpError("rate_limited", "Too many claim attempts. Try again in a few minutes.");
        }
        c.expression(NOTE);
        Element note = Xpath.element(c.doc(), NOTE, Map.of("id", customer, "note", id));
        if (note == null) {
            throw new OpError("not_found", "Your account has no credit note with that number.");
        }
        if ("claimed".equals(note.getAttribute("status"))) {
            throw new OpError("conflict", "This credit note has already been claimed.");
        }
        String stored = note.getAttribute("claim-code");
        if (stored.isEmpty() || !Util.constantTimeEquals(stored, code)) {
            throw new OpError("invalid_code", "The claim code does not match this credit note.");
        }
        note.setAttribute("status", "claimed");
        note.setAttribute("claim-code", "");
        note.removeAttribute("letter");
        note.setAttribute("claimed", Util.now());
        c.save();
        c.select(id);
        c.event("document.released", id);
        Map<String, Object> out = note(note, InvoiceSummary.currency(c, customer));
        out.put("appliedTo", "Your next invoice");
        out.put("claimed", note.getAttribute("claimed"));
        return Gql.data(out);
    }

    static Map<String, Object> note(Element note, String currency) {
        Map<String, Object> m = new LinkedHashMap<>();
        m.put("id", note.getAttribute("id"));
        m.put("issued", note.getAttribute("issued"));
        m.put("amount", new BigDecimal(note.getAttribute("amount")).doubleValue());
        m.put("currency", currency);
        m.put("reason", Util.childText(note, "reason"));
        m.put("status", note.getAttribute("status").toUpperCase(Locale.ROOT));
        return m;
    }
}
