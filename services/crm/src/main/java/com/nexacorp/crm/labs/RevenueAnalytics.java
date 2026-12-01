package com.nexacorp.crm.labs;

import com.nexacorp.crm.Call;
import com.nexacorp.crm.Log;
import com.nexacorp.crm.OpError;
import com.nexacorp.crm.Util;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import javax.xml.xpath.XPathConstants;
import javax.xml.xpath.XPathExpressionException;
import org.w3c.dom.Element;
import org.w3c.dom.Node;
import org.w3c.dom.NodeList;

/** Annual revenue of active customers in one segment (analytics.segment_revenue). */
public final class RevenueAnalytics {
    static final Set<String> SEGMENTS = Set.of("Standard", "Silver", "Gold", "Strategic");

    private RevenueAnalytics() {
    }

    public static Map<String, Object> segmentRevenue(Call c) {
        c.requireRole("analytics");
        String segment = c.str("segment").trim();
        Report report = c.secure() ? secureReport(c, segment) : vulnerableReport(c, segment);
        return report.result(c);
    }

    // @region vulnerable
    // Root cause: the segment is concatenated into the expression, every selected node is parsed
    // as a number, and the raw exception (with the expression) is sent back to the page.
    static Report vulnerableReport(Call c, String segment) {
        String expr = "/crm/customers/customer[@segment='" + segment + "' and @status='active']/billing/annual-value";
        c.expression(expr);
        try {
            NodeList nodes = (NodeList) c.xpath().evaluate(expr, c.doc(), XPathConstants.NODESET);
            Report report = new Report(segment);
            for (Node n : Util.nodes(nodes)) {
                report.add(n, Double.parseDouble(n.getTextContent().trim()));
            }
            return report;
        } catch (XPathExpressionException | NumberFormatException e) {
            String detail = e + (e.getCause() != null ? "\nCaused by: " + e.getCause() : "")
                    + "\n    while evaluating: " + expr;
            throw new OpError("report_error", "This report could not be generated.", detail);
        }
    }
    // @endregion

    // @region secure
    // Defence: the segment must be one of four names and is bound as $segment, only annual-value
    // elements are converted, and failures get a generic message; details stay in the log.
    static Report secureReport(Call c, String segment) {
        if (!SEGMENTS.contains(segment)) {
            throw new OpError("validation", "Choose a customer segment.");
        }
        String expr = "/crm/customers/customer[@segment=$segment and @status='active']/billing/annual-value";
        c.expression(expr);
        try {
            NodeList nodes = (NodeList) c.xpath(Map.of("segment", segment)).evaluate(expr, c.doc(), XPathConstants.NODESET);
            Report report = new Report(segment);
            for (Node n : Util.nodes(nodes)) {
                if (n instanceof Element e && "annual-value".equals(e.getTagName())) {
                    report.add(e, Double.parseDouble(e.getTextContent().trim()));
                }
            }
            return report;
        } catch (Exception e) {
            String incident = Util.incidentId();
            Log.warn("revenue report failed (incident " + incident + "): " + e);
            throw new OpError("report_error", "Report unavailable (incident " + incident + ").");
        }
    }
    // @endregion

    /** Rows of the chart: one per selected value, labelled with the customer's name. */
    static final class Report {
        private final String segment;
        private final List<Map<String, Object>> rows = new ArrayList<>();
        private final List<String> customers = new ArrayList<>();
        private double total;

        Report(String segment) {
            this.segment = segment;
        }

        void add(Node n, double value) {
            String label = n.getNodeName();
            if (n instanceof Element e && "annual-value".equals(e.getTagName())
                    && e.getParentNode() != null && e.getParentNode().getParentNode() instanceof Element customer) {
                label = Util.childText(customer, "name");
                customers.add(customer.getAttribute("id"));
            }
            Map<String, Object> row = new LinkedHashMap<>();
            row.put("customer", label);
            row.put("value", value);
            rows.add(row);
            total += value;
        }

        Map<String, Object> result(Call c) {
            customers.forEach(c::select);
            Map<String, Object> m = new LinkedHashMap<>();
            m.put("segment", segment);
            m.put("rows", rows);
            m.put("total", total);
            m.put("count", rows.size());
            return m;
        }
    }
}
