package com.nexacorp.crm.labs;

import com.nexacorp.crm.Call;
import com.nexacorp.crm.OpError;
import com.nexacorp.crm.Util;
import com.nexacorp.crm.Xpath;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import javax.xml.xpath.XPathConstants;
import javax.xml.xpath.XPathExpressionException;
import org.w3c.dom.Document;
import org.w3c.dom.Element;
import org.w3c.dom.NodeList;

/** Customer report definitions, queued runs and the scheduler's execution of them (reports.*). */
public final class ReportBuilder {
    static final List<String> COLUMNS = List.of("name", "region", "segment", "account-manager", "annual-value",
            "industry");
    static final List<String> DEFAULT_COLUMNS = COLUMNS.subList(0, 5);
    static final Set<String> SEGMENTS = Set.of("Standard", "Silver", "Gold", "Strategic");
    static final Set<String> REGIONS = Set.of("UKI", "EMEA", "NA", "APAC");
    static final int MAX_DEFINITIONS = 200;
    static final int MAX_RUNS = 1000;
    static final int MAX_ROWS = 500;
    static final String NO_REPORT = "We couldn't find that report.";
    static final String NO_RUN = "We couldn't find that report run.";

    private ReportBuilder() {
    }

    // ------------------------------------------------------------------------------------------ operations

    public static Map<String, Object> list(Call c) {
        c.requireRole("report-author");
        List<Map<String, Object>> definitions = new ArrayList<>();
        for (Element d : newestFirst(owned(c, "/crm/reporting/definitions/definition[@owner=$owner]"), "created")) {
            definitions.add(definition(d));
        }
        List<Map<String, Object>> runs = new ArrayList<>();
        for (Element r : newestFirst(owned(c, "/crm/reporting/runs/run[@owner=$owner]"), "queued")) {
            runs.add(runSummary(c.doc(), r));
        }
        Map<String, Object> m = new LinkedHashMap<>();
        m.put("definitions", definitions);
        m.put("runs", runs);
        return m;
    }

    public static Map<String, Object> create(Call c) {
        c.requireRole("report-author");
        String name = c.str("name").trim();
        String region = c.str("region").trim();
        String segment = c.str("segment").trim();
        List<String> columns = columns(c.strings("columns"));
        if (name.isEmpty() || name.length() > 80) {
            throw new OpError("validation", "Enter a report name of up to 80 characters.");
        }
        if (region.isEmpty() || region.length() > 40) {
            throw new OpError("validation", "Enter a region code of up to 40 characters.");
        }
        if (!SEGMENTS.contains(segment)) {
            throw new OpError("validation", "Choose a customer segment.");
        }
        if (c.secure()) {
            secureCheckRegion(region);
        }
        Document doc = c.doc();
        Element definitions = Util.ensureChild(Util.ensureChild(doc.getDocumentElement(), "reporting"), "definitions");
        List<Element> existing = Util.children(definitions, "definition");
        if (existing.size() >= MAX_DEFINITIONS) {
            throw new OpError("validation", "You have reached the limit of saved reports.");
        }
        // Stored safely: element text set through the DOM, never parsed as markup.
        Element d = doc.createElement("definition");
        d.setAttribute("id", String.format("RPT-%03d", Util.maxSuffix(existing, "id", "RPT-") + 1));
        d.setAttribute("owner", c.actorId());
        d.setAttribute("created", Util.now());
        Util.appendText(d, "name", name);
        Util.appendText(d, "dataset", "customers");
        Util.appendText(d, "region", region);
        Util.appendText(d, "segment", segment);
        Element cols = doc.createElement("columns");
        for (String col : columns) {
            Util.appendText(cols, "column", col);
        }
        d.appendChild(cols);
        definitions.appendChild(d);
        c.save();
        return Map.of("definition", definition(d));
    }

    public static Map<String, Object> get(Call c) {
        c.requireRole("report-author");
        Element d = ownedDefinition(c, c.str("id").trim());
        if (d == null) {
            throw new OpError("not_found", NO_REPORT);
        }
        List<Map<String, Object>> runs = new ArrayList<>();
        List<Element> mine = Xpath.elements(c.doc(), "/crm/reporting/runs/run[@owner=$owner and @definition=$id]",
                Map.of("owner", c.actorId(), "id", d.getAttribute("id")));
        for (Element r : newestFirst(mine, "queued")) {
            runs.add(runSummary(c.doc(), r));
        }
        Map<String, Object> m = new LinkedHashMap<>();
        m.put("definition", definition(d));
        m.put("runs", runs);
        return m;
    }

    public static Map<String, Object> run(Call c) {
        c.requireRole("report-author");
        Element d = ownedDefinition(c, c.str("id").trim());
        if (d == null) {
            throw new OpError("not_found", NO_REPORT);
        }
        Document doc = c.doc();
        Element runs = Util.ensureChild(Util.ensureChild(doc.getDocumentElement(), "reporting"), "runs");
        List<Element> existing = Util.children(runs, "run");
        if (existing.size() >= MAX_RUNS) {
            throw new OpError("validation", "The report queue is full. Try again later.");
        }
        Element r = doc.createElement("run");
        String id = String.format("RUN-%04d", Util.maxSuffix(existing, "id", "RUN-") + 1);
        r.setAttribute("id", id);
        r.setAttribute("definition", d.getAttribute("id"));
        r.setAttribute("owner", c.actorId());
        r.setAttribute("status", "queued");
        r.setAttribute("queued", Util.now());
        Util.appendText(r, "region", Util.childText(d, "region"));
        Util.appendText(r, "segment", Util.childText(d, "segment"));
        Element cols = doc.createElement("columns");
        for (String col : definitionColumns(d)) {
            Util.appendText(cols, "column", col);
        }
        r.appendChild(cols);
        runs.appendChild(r);
        c.save();
        Map<String, Object> run = new LinkedHashMap<>();
        run.put("id", id);
        run.put("status", "queued");
        return Map.of("run", run);
    }

    public static Map<String, Object> runView(Call c) {
        c.requireRole("report-author");
        String runId = c.str("run_id").trim();
        Element r = Xpath.element(c.doc(), "/crm/reporting/runs/run[@id=$id]", Map.of("id", runId));
        if (r == null || !r.getAttribute("owner").equals(c.actorId())) {
            throw new OpError("not_found", NO_RUN);
        }
        List<String> columns = runColumns(c.doc(), r);
        List<Map<String, Object>> rows = new ArrayList<>();
        for (Element row : Util.children(r, "row")) {
            Map<String, Object> cells = new LinkedHashMap<>();
            for (String col : columns) {
                cells.put(col, "");
            }
            for (Element cell : Util.children(row, "cell")) {
                if (cells.containsKey(cell.getAttribute("name"))) {
                    cells.put(cell.getAttribute("name"), cell.getTextContent());
                }
            }
            Map<String, Object> m = new LinkedHashMap<>();
            m.put("customer", row.getAttribute("customer"));
            m.put("cells", cells);
            rows.add(m);
            c.select(row.getAttribute("customer"));
        }
        Map<String, Object> run = runSummary(c.doc(), r);
        run.put("columns", columns);
        run.put("rows", rows);
        run.put("error", Util.blankToNull(Util.childText(r, "error")));
        c.reportMode(r.getAttribute("mode").isEmpty() ? c.mode() : r.getAttribute("mode"));
        c.trigger(Util.blankToNull(r.getAttribute("trigger")));
        c.expression(c.lab().runExpression(runId));
        return Map.of("run", run);
    }

    // ------------------------------------------------------------------------------------------ scheduler

    /** Executes every queued run with the lab's current mode. Called by the scheduler with the lock held. */
    public static int executeQueued(Call c) {
        List<Element> queued = Xpath.elements(c.doc(), "/crm/reporting/runs/run[@status='queued']");
        for (Element run : queued) {
            execute(c, run);
        }
        if (!queued.isEmpty()) {
            c.save();
        }
        return queued.size();
    }

    static void execute(Call c, Element run) {
        Document doc = c.doc();
        String region = Util.childText(run, "region");
        String segment = Util.childText(run, "segment");
        List<String> columns = runColumns(doc, run);
        try {
            List<Element> customers = c.secure() ? secureSelect(c, region, segment)
                    : vulnerableSelect(c, region, segment);
            for (Element cust : customers.subList(0, Math.min(customers.size(), MAX_ROWS))) {
                Element row = doc.createElement("row");
                row.setAttribute("customer", cust.getAttribute("id"));
                for (String col : columns) {
                    Element cell = Util.appendText(row, "cell", cell(cust, col));
                    cell.setAttribute("name", col);
                }
                run.appendChild(row);
            }
            run.setAttribute("status", "complete");
        } catch (XPathExpressionException e) {
            run.setAttribute("status", "failed");
            Util.appendText(run, "error", "The report could not be run.");
        }
        run.setAttribute("mode", c.mode());
        run.setAttribute("trigger", "scheduled");
        run.setAttribute("executed", Util.now());
        c.lab().noteRunExpression(run.getAttribute("id"), c.expression());
    }

    // @region vulnerable
    // Root cause: the scheduler concatenates the stored region and segment into the expression. They
    // were saved safely, but nothing ever checked what they contain.
    static List<Element> vulnerableSelect(Call c, String region, String segment) throws XPathExpressionException {
        String expr = "/crm/customers/customer[@region='" + region + "' and @segment='" + segment
                + "' and not(@watchlist='true')]";
        c.expression(expr);
        return Util.elements((NodeList) c.xpath().evaluate(expr, c.doc(), XPathConstants.NODESET));
    }
    // @endregion

    // @region secure
    // Defence: the region must be a reference code when the report is saved, the runner binds $region
    // and $segment, and watch-list customers are removed in code.
    static void secureCheckRegion(String region) {
        if (!REGIONS.contains(region)) {
            throw new OpError("validation", "Choose a region code: UKI, EMEA, NA or APAC.");
        }
    }

    static List<Element> secureSelect(Call c, String region, String segment) throws XPathExpressionException {
        String expr = "/crm/customers/customer[@region=$region and @segment=$segment and not(@watchlist='true')]";
        c.expression(expr);
        Map<String, Object> vars = Map.of("region", region, "segment", segment);
        NodeList nodes = (NodeList) c.xpath(vars).evaluate(expr, c.doc(), XPathConstants.NODESET);
        List<Element> customers = new ArrayList<>();
        for (Element e : Util.elements(nodes)) {
            if ("customer".equals(e.getTagName()) && !"true".equals(e.getAttribute("watchlist"))) {
                customers.add(e);
            }
        }
        return customers;
    }
    // @endregion

    // ------------------------------------------------------------------------------------------ helpers

    static String cell(Element customer, String column) {
        return switch (column) {
            case "region", "segment" -> customer.getAttribute(column);
            case "annual-value" -> Util.childText(Util.child(customer, "billing"), "annual-value");
            default -> Util.childText(customer, column);
        };
    }

    static List<String> columns(List<String> requested) {
        if (requested.isEmpty()) {
            return DEFAULT_COLUMNS;
        }
        for (String col : requested) {
            if (!COLUMNS.contains(col)) {
                throw new OpError("validation", "Choose the columns to include from the list.");
            }
        }
        List<String> out = new ArrayList<>();
        for (String col : COLUMNS) {
            if (requested.contains(col)) {
                out.add(col);
            }
        }
        return out;
    }

    private static List<Element> owned(Call c, String expression) {
        return Xpath.elements(c.doc(), expression, Map.of("owner", c.actorId()));
    }

    private static Element ownedDefinition(Call c, String id) {
        Element d = Xpath.element(c.doc(), "/crm/reporting/definitions/definition[@id=$id]", Map.of("id", id));
        return d != null && d.getAttribute("owner").equals(c.actorId()) ? d : null;
    }

    private static List<Element> newestFirst(List<Element> list, String timeAttribute) {
        List<Element> sorted = new ArrayList<>(list);
        sorted.sort(Comparator.comparing((Element e) -> e.getAttribute(timeAttribute))
                .thenComparing(e -> e.getAttribute("id")).reversed());
        return sorted;
    }

    private static List<String> definitionColumns(Element d) {
        List<String> out = new ArrayList<>();
        for (Element col : Util.children(Util.child(d, "columns"), "column")) {
            out.add(col.getTextContent().trim());
        }
        return out.isEmpty() ? DEFAULT_COLUMNS : out;
    }

    /** The run's own copy of the columns, else its definition's (baseline runs carry no copy). */
    private static List<String> runColumns(Document doc, Element run) {
        Element copy = Util.child(run, "columns");
        if (copy != null) {
            return definitionColumns(run);
        }
        Element d = Xpath.element(doc, "/crm/reporting/definitions/definition[@id=$id]",
                Map.of("id", run.getAttribute("definition")));
        return d == null ? DEFAULT_COLUMNS : definitionColumns(d);
    }

    static Map<String, Object> definition(Element d) {
        Map<String, Object> m = new LinkedHashMap<>();
        m.put("id", d.getAttribute("id"));
        m.put("name", Util.childText(d, "name"));
        m.put("region", Util.childText(d, "region"));
        m.put("segment", Util.childText(d, "segment"));
        m.put("columns", definitionColumns(d));
        m.put("owner", d.getAttribute("owner"));
        m.put("created", d.getAttribute("created"));
        return m;
    }

    private static Map<String, Object> runSummary(Document doc, Element r) {
        Element d = Xpath.element(doc, "/crm/reporting/definitions/definition[@id=$id]",
                Map.of("id", r.getAttribute("definition")));
        Map<String, Object> m = new LinkedHashMap<>();
        m.put("id", r.getAttribute("id"));
        m.put("definition", r.getAttribute("definition"));
        m.put("name", d == null ? "" : Util.childText(d, "name"));
        m.put("status", r.getAttribute("status"));
        m.put("mode", Util.blankToNull(r.getAttribute("mode")));
        m.put("trigger", Util.blankToNull(r.getAttribute("trigger")));
        m.put("queued", Util.blankToNull(r.getAttribute("queued")));
        m.put("executed", Util.blankToNull(r.getAttribute("executed")));
        return m;
    }
}
