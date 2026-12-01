package com.nexacorp.crm.labs;

import com.nexacorp.crm.Call;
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
import org.w3c.dom.NodeList;

/** Project portfolio filter (projects.list). */
public final class ProjectFilter {
    static final Set<String> STATUSES = Set.of("active", "planned", "closed", "all");

    private ProjectFilter() {
    }

    public static Map<String, Object> list(Call c) {
        String year = c.str("year", "2026").trim();
        String status = c.str("status", "all").trim();
        if (!STATUSES.contains(status)) {
            status = "all";
        }
        List<Element> projects;
        try {
            projects = c.secure() ? secureProjects(c, year, status) : vulnerableProjects(c, year, status);
        } catch (XPathExpressionException e) {
            throw new OpError("query_error", "The portfolio couldn't be filtered.");
        }
        List<Map<String, Object>> rows = new ArrayList<>();
        for (Element p : projects) {
            rows.add(project(p));
            c.select(p.getAttribute("id"));
        }
        return Map.of("projects", rows);
    }

    // @region vulnerable
    // Root cause: the year is placed in the expression without quotes, so "2026 or 1=1" rewrites
    // the predicate without needing a quote at all.
    static List<Element> vulnerableProjects(Call c, String year, String status) throws XPathExpressionException {
        String expr = "/crm/portfolio/project[@classification='internal'"
                + ("all".equals(status) ? "" : " and @status='" + status + "'")
                + " and @fiscal-year=" + year + "]";
        c.expression(expr);
        return Util.elements((NodeList) c.xpath().evaluate(expr, c.doc(), XPathConstants.NODESET));
    }
    // @endregion

    // @region secure
    // Defence: the year is parsed as an integer and bound as $year, the status comes from a fixed
    // list and is bound as $status, and restricted projects are removed in code for non-executives.
    static List<Element> secureProjects(Call c, String year, String status) throws XPathExpressionException {
        int fiscalYear;
        try {
            fiscalYear = Integer.parseInt(year);
        } catch (NumberFormatException e) {
            fiscalYear = 0;
        }
        if (fiscalYear < 2018 || fiscalYear > 2030) {
            throw new OpError("validation", "Choose a fiscal year between 2018 and 2030.");
        }
        String expr = "/crm/portfolio/project[@classification='internal'"
                + ("all".equals(status) ? "" : " and @status=$status") + " and @fiscal-year=$year]";
        c.expression(expr);
        Map<String, Object> vars = Map.of("year", (double) fiscalYear, "status", status);
        NodeList nodes = (NodeList) c.xpath(vars).evaluate(expr, c.doc(), XPathConstants.NODESET);
        List<Element> visible = new ArrayList<>();
        for (Element p : Util.elements(nodes)) {
            if (!"restricted".equals(p.getAttribute("classification")) || c.actorHas("executive")) {
                visible.add(p);
            }
        }
        return visible;
    }
    // @endregion

    static Map<String, Object> project(Element p) {
        Map<String, Object> m = new LinkedHashMap<>();
        m.put("id", p.getAttribute("id"));
        m.put("name", Util.childText(p, "name"));
        m.put("year", Util.number(p.getAttribute("fiscal-year")));
        m.put("status", p.getAttribute("status"));
        m.put("classification", p.getAttribute("classification"));
        m.put("sponsor", Util.childText(p, "sponsor"));
        m.put("manager", Util.childText(p, "manager"));
        m.put("customer", Util.childText(p, "customer"));
        m.put("budget", Util.number(Util.childText(p, "budget")));
        m.put("spent", Util.number(Util.childText(p, "spent")));
        m.put("progress", Util.number(Util.childText(p, "progress")));
        return m;
    }
}
