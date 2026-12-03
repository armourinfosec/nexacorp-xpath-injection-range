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
 * TreasuryServices SOAP service (PLAN §14). FindFacility (soap.treasury_find_facility) tells the payments hub how
 * many active or committed syndicated facilities a bank takes part in, as agent, arranger or lender, by the bank's
 * counterparty number; the answer is a count and nothing else. ReleaseFacility (soap.treasury_release_facility)
 * releases a facility's pending drawdown with its single-use release code (ten attempts per five minutes).
 * Request fields are checked against the integration schema's types in both builds, and the messages are the
 * schema validator's: SafeToken is an xsd:token (whitespace collapsed) of at most 64 characters without quotation
 * marks.
 */
public final class FacilityFinder {
    public static final String NS = "urn:nexacorp:treasury:2025";
    static final int MAX_TOKEN = 64;
    static final Pattern SAFE_TOKEN = Pattern.compile("[^'\"]+");
    static final Pattern COUNTERPARTY = Pattern.compile("\\d{5}");
    static final Pattern FACILITY_ID = Pattern.compile("[A-Z]{3}-\\d{4}-\\d{2}");
    static final Pattern RELEASE_CODE = Pattern.compile("[A-HJ-NP-Z2-9]{10}");
    static final String FACILITIES = "/crm/finance/facilities/facility[(@status='active' or @status='committed')"
            + " and ";
    static final String BOUND = FACILITIES
            + "(@agent=$lender or @arranger=$lender or lenders/lender/@counterparty=$lender)]";
    static final String FACILITY = "/crm/finance/facilities/facility[@id=$id]";
    static final String SEARCH_FAILED = "The facility search could not be completed.";

    private FacilityFinder() {
    }

    public static Map<String, Object> find(Call c) throws Exception {
        return Soap.handle(c, Set.of(NS), "FindFacility", FacilityFinder::runFind);
    }

    public static Map<String, Object> release(Call c) throws Exception {
        return Soap.handle(c, Set.of(NS), "ReleaseFacility", FacilityFinder::runRelease);
    }

    static Map<String, Object> runFind(Call c, Soap.Request rq) {
        String lender = token(rq, "lender", SAFE_TOKEN, "SafeToken");
        List<Element> found;
        try {
            found = c.secure() ? secureFind(c, lender) : vulnerableFind(c, lender);
        } catch (XPathExpressionException e) {
            throw Soap.Fault.server(SEARCH_FAILED, null);
        }
        for (Element facility : found) {
            c.select(facility.getAttribute("id"));
        }
        return Soap.respond(rq, NS, "trs", "FindFacility", out -> Soap.add(out, "matches",
                String.valueOf(found.size())));
    }

    // @region vulnerable
    // Root cause: the counterparty number is pasted into the expression without quotes, three times (agent,
    // arranger, lender). The schema type keeps quotation marks out, so the developer took the value as safe, but in
    // a numeric position any XPath that fits in 64 characters is evaluated; only the count comes back.
    static List<Element> vulnerableFind(Call c, String lender) throws XPathExpressionException {
        String expr = FACILITIES + "(@agent=" + lender + " or @arranger=" + lender
                + " or lenders/lender/@counterparty=" + lender + ")]";
        c.expression(expr);
        return Util.elements((NodeList) c.xpath().evaluate(expr, c.doc(), XPathConstants.NODESET));
    }
    // @endregion

    // @region secure
    // Defence: the counterparty number must be five digits and is bound as $lender in every place it is used.
    static List<Element> secureFind(Call c, String lender) throws XPathExpressionException {
        if (!COUNTERPARTY.matcher(lender).matches()) {
            throw Soap.Fault.client("lender is a counterparty number of five digits, such as 30418.");
        }
        c.expression(BOUND);
        return Util.elements((NodeList) c.xpath(Map.of("lender", lender))
                .evaluate(BOUND, c.doc(), XPathConstants.NODESET));
    }
    // @endregion

    /** ReleaseFacility: the same in both builds (schema types, rate limit, constant-time code check). */
    static Map<String, Object> runRelease(Call c, Soap.Request rq) {
        String id = token(rq, "facilityId", FACILITY_ID, "FacilityId");
        String code = token(rq, "releaseCode", RELEASE_CODE, "ReleaseCode");
        if (!c.lab().limiter().tryAcquire("facility.release")) {
            throw Soap.Fault.client("Too many release attempts. Try again later.");
        }
        c.expression(FACILITY);
        Element facility = Xpath.element(c.doc(), FACILITY, Map.of("id", id));
        if (facility == null) {
            throw Soap.Fault.client("No facility has that id.");
        }
        Element drawdown = Xpath.element(facility, "drawdown[@status='pending']");
        if (drawdown == null) {
            throw Soap.Fault.client("The facility has no drawdown waiting for release.");
        }
        String stored = drawdown.getAttribute("release-code");
        if (stored.isEmpty() || !Util.constantTimeEquals(stored, code)) {
            throw Soap.Fault.client("The release code is not valid for this drawdown.");
        }
        c.select(id);
        c.event("document.released", id);
        return Soap.respond(rq, NS, "trs", "ReleaseFacility", out -> {
            Soap.add(out, "facilityId", id);
            Soap.add(out, "drawdownId", drawdown.getAttribute("id"));
            Soap.add(out, "status", "released");
            Soap.add(out, "amount", drawdown.getAttribute("amount"))
                    .setAttribute("currency", drawdown.getAttribute("currency"));
            Soap.add(out, "valueDate", drawdown.getAttribute("value-date"));
            Soap.add(out, "releasedAt", Util.now());
        });
    }

    /**
     * A request field of an xsd:token type: whitespace collapsed, at most 64 characters, matching the type's
     * pattern. Faults quote the schema validator's messages.
     */
    static String token(Soap.Request rq, String field, Pattern pattern, String type) {
        Element e = Soap.child(rq.operation(), NS, field);
        if (e == null) {
            throw Soap.Fault.client("Unmarshalling Error: cvc-complex-type.2.4.b: The content of element 'trs:"
                    + rq.operation().getLocalName() + "' is not complete. One of '{\"" + NS + "\":" + field
                    + "}' is expected.");
        }
        String value = Util.normalizeSpace(e.getTextContent());
        if (value.length() > MAX_TOKEN) {
            throw Soap.Fault.client("Unmarshalling Error: cvc-maxLength-valid: Value '" + value + "' with length = '"
                    + value.length() + "' is not facet-valid with respect to maxLength '" + MAX_TOKEN + "' for type '"
                    + type + "'.");
        }
        if (!pattern.matcher(value).matches()) {
            throw Soap.Fault.client("Unmarshalling Error: cvc-pattern-valid: Value '" + value + "' is not "
                    + "facet-valid with respect to pattern '" + pattern.pattern() + "' for type '" + type + "'.");
        }
        return value;
    }
}
