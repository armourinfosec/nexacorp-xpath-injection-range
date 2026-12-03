package com.nexacorp.crm.labs;

import com.nexacorp.crm.Call;
import com.nexacorp.crm.OpError;
import com.nexacorp.crm.Util;
import com.nexacorp.crm.Xpath;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import javax.xml.xpath.XPathConstants;
import javax.xml.xpath.XPathExpressionException;
import org.w3c.dom.Element;
import org.w3c.dom.NodeList;

/**
 * Account managers' territory and pipeline: PUT /api/v2/me/territory (rest.territory_set), GET /api/v2/me/territory
 * (rest.territory_get) and GET /api/v2/me/pipeline (rest.my_pipeline). The API edge forwards only GET and POST, so
 * clients send PUT as POST with X-HTTP-Method-Override: PUT.
 */
public final class TerritoryPipeline {
    static final Set<String> REGIONS = Set.of("UKI", "EMEA", "NA", "APAC");
    static final String MINE = "/crm/reporting/territories/territory[@actor=$actor]";
    static final int MAX_REGION = 200;

    private TerritoryPipeline() {
    }

    public static Map<String, Object> get(Call c) {
        Element mine = mine(c);
        Map<String, Object> out = new LinkedHashMap<>();
        out.put("region", mine == null ? null : mine.getAttribute("region"));
        out.put("updated", mine == null ? null : mine.getAttribute("updated"));
        return Rest.reply(out);
    }

    public static Map<String, Object> set(Call c) {
        Object value = Rest.jsonObject(c).get("region");
        if (!(value instanceof String region) || region.isBlank() || region.length() > MAX_REGION) {
            return Rest.error(c, 400, "invalid_request", "Send {\"region\": \"<region code>\"}.", "validation");
        }
        if (!(c.secure() ? secureAccept(region) : vulnerableAccept(region))) {
            return Rest.error(c, 400, "invalid_region", "The region must be one of UKI, EMEA, NA or APAC.",
                    "validation");
        }
        if (c.actorId().isEmpty()) {
            throw new OpError("unauthorized", "Sign in first.");
        }
        Element mine = mine(c);
        if (mine == null) {
            Element territories = Util.ensureChild(Util.ensureChild(c.doc().getDocumentElement(), "reporting"),
                    "territories");
            mine = c.doc().createElement("territory");
            mine.setAttribute("actor", c.actorId());
            territories.appendChild(mine);
        }
        mine.setAttribute("region", region);
        mine.setAttribute("updated", Util.now());
        c.save();
        return get(c);
    }

    public static Map<String, Object> pipeline(Call c) {
        Element mine = mine(c);
        String region = mine == null ? "" : mine.getAttribute("region");
        if (region.isEmpty()) {
            return Rest.reply(Map.of("region", "", "customers", List.of(),
                    "message", "Set your territory with PUT /api/v2/me/territory."));
        }
        List<Element> rows;
        try {
            rows = c.secure() ? securePipeline(c, region) : vulnerablePipeline(c, region);
        } catch (XPathExpressionException e) {
            return Rest.error(c, 500, "internal", "The pipeline could not be built.", "query_error");
        }
        List<Map<String, Object>> customers = new ArrayList<>();
        for (Element row : rows) {
            c.select(row.getAttribute("id"));
            Element billing = Util.child(row, "billing");
            Map<String, Object> m = new LinkedHashMap<>();
            m.put("id", row.getAttribute("id"));
            m.put("name", Util.childText(row, "name"));
            m.put("industry", Util.childText(row, "industry"));
            m.put("segment", row.getAttribute("segment"));
            m.put("region", row.getAttribute("region"));
            m.put("status", row.getAttribute("status"));
            m.put("annual_value", Util.number(billing == null ? "" : Util.childText(billing, "annual-value")));
            customers.add(m);
        }
        return Rest.reply(Map.of("region", region, "count", customers.size(), "customers", customers));
    }

    // @region vulnerable
    // Root cause: the stored territory is trusted as if it were server data. It was saved without checks,
    // and the pipeline query, run later with no input at all, concatenates it into the predicate.
    static boolean vulnerableAccept(String region) {
        return true; // any text up to 200 characters is stored
    }

    static List<Element> vulnerablePipeline(Call c, String region) throws XPathExpressionException {
        String expr = "/crm/customers/customer[@region='" + region + "' and @watchlist='false']";
        c.expression(expr);
        return Util.elements((NodeList) c.xpath().evaluate(expr, c.doc(), XPathConstants.NODESET));
    }
    // @endregion

    // @region secure
    // Defence: the region is checked against the region list when it is written, checked again when it is
    // read, and bound as $region, so stored data can never change the expression.
    static boolean secureAccept(String region) {
        return REGIONS.contains(region);
    }

    static List<Element> securePipeline(Call c, String region) throws XPathExpressionException {
        String expr = "/crm/customers/customer[@region=$region and @watchlist='false']";
        c.expression(expr);
        if (!secureAccept(region)) {
            return List.of();
        }
        return Util.elements((NodeList) c.xpath(Map.of("region", region))
                .evaluate(expr, c.doc(), XPathConstants.NODESET));
    }
    // @endregion

    static Element mine(Call c) {
        return Xpath.element(c.doc(), MINE, Map.of("actor", c.actorId()));
    }
}
