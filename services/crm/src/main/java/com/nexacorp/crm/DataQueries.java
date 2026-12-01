package com.nexacorp.crm;

import java.util.ArrayList;
import java.util.Comparator;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import org.w3c.dom.Document;
import org.w3c.dom.Element;

/**
 * POST /v1/data/<query>: reads of the baseline CRM document for the pages that are not labs, plus the audit and
 * ticket journals. Always the safe implementation: constant or bound expressions, never mode-dependent.
 */
public final class DataQueries {
    static final List<String> SEGMENTS = List.of("Standard", "Silver", "Gold", "Strategic");
    static final List<String> REGIONS = List.of("UKI", "EMEA", "NA", "APAC");
    static final Set<String> QUERIES = Set.of("customers_list", "customer", "project", "analytics_overview",
            "customer_portal", "tickets", "ticket", "ticket_create", "stats", "audit", "audit_append");
    static final int MAX_TICKETS = 2000;
    static final int MAX_AUDIT_EVENTS = 5000;

    private final LabStore store;

    public DataQueries(LabStore store) {
        this.store = store;
    }

    public boolean exists(String query) {
        return QUERIES.contains(query);
    }

    /** Body: {"params": {...}, "actor": ...}; a body without "params" is taken as the params themselves. */
    public Map<String, Object> run(String query, Map<String, Object> body) {
        Map<String, Object> params = body.get("params") instanceof Map<?, ?>
                ? Operations.asMap(body.get("params")) : body;
        Actor actor = Actor.from(body.get("actor"));
        LabStore.Baseline b = store.baseline();
        b.lock().lock();
        try {
            Map<String, Object> result = switch (query) {
                case "customers_list" -> customersList(b.crm(), params);
                case "customer" -> customer(b.crm(), params);
                case "project" -> project(b.crm(), params, actor);
                case "analytics_overview" -> analyticsOverview(b.crm());
                case "customer_portal" -> customerPortal(b.crm(), params);
                case "tickets" -> tickets(b.crm(), params);
                case "ticket" -> ticket(b.crm(), params);
                case "ticket_create" -> ticketCreate(b.crm(), params, actor);
                case "stats" -> stats(b.crm());
                case "audit" -> audit(b.audit(), params);
                case "audit_append" -> auditAppend(b.audit(), params);
                default -> throw new OpError("not_found", "Unknown query.");
            };
            Map<String, Object> out = new LinkedHashMap<>();
            out.put("ok", true);
            out.put("result", result);
            return out;
        } catch (OpError e) {
            Map<String, Object> err = new LinkedHashMap<>();
            err.put("kind", e.kind());
            err.put("message", e.getMessage());
            Map<String, Object> out = new LinkedHashMap<>();
            out.put("ok", false);
            out.put("error", err);
            return out;
        } finally {
            b.lock().unlock();
        }
    }

    // ------------------------------------------------------------------------------------------ params

    private static String str(Map<String, Object> params, String name, int max) {
        Object v = params.get(name);
        String s = v == null ? "" : (v instanceof String str ? str : Json.write(v));
        if (s.length() > max) {
            throw new OpError("validation", "That value is too long.");
        }
        return s.trim();
    }

    private static int integer(Map<String, Object> params, String name, int fallback, int min, int max) {
        String s = str(params, name, 32);
        int v;
        try {
            v = s.isEmpty() ? fallback : Integer.parseInt(s);
        } catch (NumberFormatException e) {
            v = fallback;
        }
        return Math.max(min, Math.min(max, v));
    }

    private static List<String> roles(Map<String, Object> params, Actor actor) {
        List<String> roles = new ArrayList<>();
        if (params.get("roles") instanceof List<?> list) {
            for (Object o : list) {
                if (o instanceof String s) {
                    roles.add(s);
                }
            }
        }
        if (actor != null) {
            roles.addAll(actor.roles());
        }
        return roles;
    }

    // ------------------------------------------------------------------------------------------ customers

    private static List<Element> customers(Document crm) {
        return Xpath.elements(crm, "/crm/customers/customer");
    }

    private static Element customerById(Document crm, String id) {
        return Xpath.element(crm, "/crm/customers/customer[@id=$id]", Map.of("id", id));
    }

    private static Map<String, Object> customerSummary(Element c) {
        Map<String, Object> m = new LinkedHashMap<>();
        m.put("id", c.getAttribute("id"));
        m.put("name", Util.childText(c, "name"));
        m.put("industry", Util.childText(c, "industry"));
        m.put("segment", c.getAttribute("segment"));
        m.put("region", c.getAttribute("region"));
        m.put("account_manager", Util.childText(c, "account-manager"));
        m.put("annual_value", Util.number(Util.childText(Util.child(c, "billing"), "annual-value")));
        m.put("status", c.getAttribute("status"));
        return m;
    }

    Map<String, Object> customersList(Document crm, Map<String, Object> params) {
        String segment = str(params, "segment", 40);
        String region = str(params, "region", 40);
        int pageSize = integer(params, "page_size", 25, 1, 100);
        List<Map<String, Object>> matches = new ArrayList<>();
        for (Element c : customers(crm)) {
            if ((segment.isEmpty() || segment.equals(c.getAttribute("segment")))
                    && (region.isEmpty() || region.equals(c.getAttribute("region")))) {
                matches.add(customerSummary(c));
            }
        }
        int pages = Math.max(1, (matches.size() + pageSize - 1) / pageSize);
        int page = integer(params, "page", 1, 1, pages);
        int from = (page - 1) * pageSize;
        Map<String, Object> m = new LinkedHashMap<>();
        m.put("customers", new ArrayList<>(matches.subList(Math.min(from, matches.size()),
                Math.min(from + pageSize, matches.size()))));
        m.put("page", page);
        m.put("page_size", pageSize);
        m.put("total", matches.size());
        m.put("pages", pages);
        return m;
    }

    Map<String, Object> customer(Document crm, Map<String, Object> params) {
        Element c = customerById(crm, str(params, "id", 64));
        if (c == null) {
            throw new OpError("not_found", "We couldn't find that customer.");
        }
        Map<String, Object> m = customerSummary(c);
        Element am = Util.child(c, "account-manager");
        m.put("account_manager", manager(am));
        m.put("website", Util.childText(c, "website"));
        m.put("address", Util.childText(c, "address"));
        m.put("since", Util.childText(c, "since"));
        List<Map<String, Object>> contacts = new ArrayList<>();
        for (Element ct : Util.children(Util.child(c, "contacts"), "contact")) {
            Map<String, Object> x = new LinkedHashMap<>();
            x.put("name", Util.childText(ct, "name"));
            x.put("title", Util.childText(ct, "title"));
            x.put("email", Util.childText(ct, "email"));
            x.put("phone", Util.childText(ct, "phone"));
            x.put("primary", "true".equals(ct.getAttribute("primary")));
            contacts.add(x);
        }
        m.put("contacts", contacts);
        Element billing = Util.child(c, "billing");
        Map<String, Object> bill = new LinkedHashMap<>();
        bill.put("currency", billing == null ? "" : billing.getAttribute("currency"));
        bill.put("terms", Util.childText(billing, "terms"));
        bill.put("annual_value", Util.number(Util.childText(billing, "annual-value")));
        bill.put("credit_limit", Util.number(Util.childText(billing, "credit-limit")));
        bill.put("invoices", invoices(billing));
        m.put("billing", bill);
        return Map.of("customer", m);
    }

    private static Map<String, Object> manager(Element am) {
        Map<String, Object> m = new LinkedHashMap<>();
        m.put("id", am == null ? "" : am.getAttribute("ref"));
        m.put("name", am == null ? "" : am.getTextContent().trim());
        return m;
    }

    private static List<Map<String, Object>> invoices(Element billing) {
        List<Map<String, Object>> out = new ArrayList<>();
        for (Element inv : Util.children(Util.child(billing, "invoices"), "invoice")) {
            Map<String, Object> x = new LinkedHashMap<>();
            x.put("number", inv.getAttribute("number"));
            x.put("issued", inv.getAttribute("issued"));
            x.put("amount", Util.number(inv.getAttribute("amount")));
            x.put("status", inv.getAttribute("status"));
            out.add(x);
        }
        return out;
    }

    // ------------------------------------------------------------------------------------------ projects

    Map<String, Object> project(Document crm, Map<String, Object> params, Actor actor) {
        Element p = Xpath.element(crm, "/crm/portfolio/project[@id=$id]", Map.of("id", str(params, "id", 64)));
        if (p == null || ("restricted".equals(p.getAttribute("classification"))
                && !roles(params, actor).contains("executive"))) {
            throw new OpError("not_found", "We couldn't find that project.");
        }
        Map<String, Object> m = new LinkedHashMap<>();
        m.put("id", p.getAttribute("id"));
        m.put("name", Util.childText(p, "name"));
        m.put("description", Util.childText(p, "description"));
        m.put("year", Util.number(p.getAttribute("fiscal-year")));
        m.put("status", p.getAttribute("status"));
        m.put("classification", p.getAttribute("classification"));
        m.put("sponsor", manager(Util.child(p, "sponsor")));
        m.put("manager", manager(Util.child(p, "manager")));
        Element cust = Util.child(p, "customer");
        m.put("customer", cust == null ? null : manager(cust));
        m.put("budget", Util.number(Util.childText(p, "budget")));
        m.put("spent", Util.number(Util.childText(p, "spent")));
        m.put("progress", Util.number(Util.childText(p, "progress")));
        return Map.of("project", m);
    }

    // ------------------------------------------------------------------------------------------ analytics

    Map<String, Object> analyticsOverview(Document crm) {
        Map<String, double[]> bySegment = new LinkedHashMap<>();
        Map<String, double[]> byRegion = new LinkedHashMap<>();
        SEGMENTS.forEach(s -> bySegment.put(s, new double[2]));
        REGIONS.forEach(r -> byRegion.put(r, new double[2]));
        double total = 0;
        int count = 0;
        for (Element c : Xpath.elements(crm, "/crm/customers/customer[@status='active']")) {
            Object v = Util.number(Util.childText(Util.child(c, "billing"), "annual-value"));
            double value = v instanceof Number n ? n.doubleValue() : 0;
            total += value;
            count++;
            double[] s = bySegment.computeIfAbsent(c.getAttribute("segment"), k -> new double[2]);
            s[0]++;
            s[1] += value;
            double[] r = byRegion.computeIfAbsent(c.getAttribute("region"), k -> new double[2]);
            r[0]++;
            r[1] += value;
        }
        Map<String, Object> m = new LinkedHashMap<>();
        m.put("active_customers", count);
        m.put("total_annual_value", total);
        m.put("by_segment", buckets("segment", bySegment));
        m.put("by_region", buckets("region", byRegion));
        return m;
    }

    private static List<Map<String, Object>> buckets(String key, Map<String, double[]> values) {
        List<Map<String, Object>> out = new ArrayList<>();
        values.forEach((k, v) -> {
            Map<String, Object> x = new LinkedHashMap<>();
            x.put(key, k);
            x.put("customers", (long) v[0]);
            x.put("annual_value", v[1]);
            out.add(x);
        });
        return out;
    }

    // ------------------------------------------------------------------------------------------ customer portal

    Map<String, Object> customerPortal(Document crm, Map<String, Object> params) {
        Element a = Xpath.element(crm, "/crm/portal-accounts/account[@id=$id]",
                Map.of("id", str(params, "account_id", 64)));
        if (a == null) {
            throw new OpError("not_found", "We couldn't find that account.");
        }
        Element company = Util.child(a, "company");
        String customerId = company == null ? "" : company.getAttribute("ref");
        Element c = customerById(crm, customerId);
        Map<String, Object> account = new LinkedHashMap<>();
        account.put("id", a.getAttribute("id"));
        account.put("number", Util.childText(a, "number"));
        account.put("company", Util.childText(a, "company"));
        account.put("customer", customerId);
        account.put("email", Util.childText(a, "email"));
        Map<String, Object> m = new LinkedHashMap<>();
        m.put("account", account);
        m.put("account_manager", manager(Util.child(c, "account-manager")));
        m.put("invoices", invoices(Util.child(c, "billing")));
        List<Map<String, Object>> open = new ArrayList<>();
        for (Element t : ticketsFor(crm, customerId)) {
            if ("open".equals(t.getAttribute("status")) || "pending".equals(t.getAttribute("status"))) {
                open.add(ticketSummary(crm, t));
            }
        }
        m.put("tickets", open);
        return m;
    }

    // ------------------------------------------------------------------------------------------ support tickets

    private static List<Element> ticketsFor(Document crm, String customer) {
        List<Element> list = customer.isEmpty() ? Xpath.elements(crm, "/crm/support/ticket")
                : Xpath.elements(crm, "/crm/support/ticket[@customer=$c]", Map.of("c", customer));
        list.sort(Comparator.comparing((Element t) -> t.getAttribute("created"))
                .thenComparing(t -> t.getAttribute("id")).reversed());
        return list;
    }

    private static Map<String, Object> ticketSummary(Document crm, Element t) {
        Element c = customerById(crm, t.getAttribute("customer"));
        Map<String, Object> m = new LinkedHashMap<>();
        m.put("id", t.getAttribute("id"));
        m.put("customer", t.getAttribute("customer"));
        m.put("customer_name", c == null ? "" : Util.childText(c, "name"));
        m.put("status", t.getAttribute("status"));
        m.put("priority", t.getAttribute("priority"));
        m.put("created", t.getAttribute("created"));
        m.put("subject", Util.childText(t, "subject"));
        m.put("assignee", Util.childText(t, "assignee"));
        return m;
    }

    Map<String, Object> tickets(Document crm, Map<String, Object> params) {
        String status = str(params, "status", 20);
        List<Map<String, Object>> out = new ArrayList<>();
        for (Element t : ticketsFor(crm, str(params, "customer", 64))) {
            if (status.isEmpty() || status.equals(t.getAttribute("status"))) {
                out.add(ticketSummary(crm, t));
            }
        }
        return Map.of("tickets", out);
    }

    Map<String, Object> ticket(Document crm, Map<String, Object> params) {
        Element t = Xpath.element(crm, "/crm/support/ticket[@id=$id]", Map.of("id", str(params, "id", 64)));
        String customer = str(params, "customer", 64);
        if (t == null || (!customer.isEmpty() && !customer.equals(t.getAttribute("customer")))) {
            throw new OpError("not_found", "We couldn't find that support request.");
        }
        return Map.of("ticket", ticketDetail(crm, t));
    }

    private static Map<String, Object> ticketDetail(Document crm, Element t) {
        Map<String, Object> m = ticketSummary(crm, t);
        List<Map<String, Object>> messages = new ArrayList<>();
        for (Element msg : Util.children(t, "message")) {
            Map<String, Object> x = new LinkedHashMap<>();
            x.put("author", msg.getAttribute("author"));
            x.put("time", msg.getAttribute("time"));
            x.put("text", msg.getTextContent().trim());
            messages.add(x);
        }
        m.put("messages", messages);
        return m;
    }

    Map<String, Object> ticketCreate(Document crm, Map<String, Object> params, Actor actor) {
        String customer = str(params, "customer", 64);
        String subject = str(params, "subject", 512);
        String message = str(params, "message", 4000);
        if (customerById(crm, customer) == null) {
            throw new OpError("not_found", "We couldn't find that customer.");
        }
        if (subject.isEmpty() || subject.length() > 120) {
            throw new OpError("validation", "Enter a subject of up to 120 characters.");
        }
        if (message.isEmpty()) {
            throw new OpError("validation", "Enter a message.");
        }
        Element support = Util.ensureChild(crm.getDocumentElement(), "support");
        List<Element> existing = Util.children(support, "ticket");
        if (existing.size() >= MAX_TICKETS) {
            throw new OpError("validation", "Support requests can't be raised right now. Please call us instead.");
        }
        String author = actor != null && "employee".equals(actor.kind()) ? "nexacorp" : "customer";
        String actorRef = str(params, "actor", 64);
        String now = Util.now();
        Element t = crm.createElement("ticket");
        t.setAttribute("id", "TCK-" + (Util.maxSuffix(existing, "id", "TCK-") + 1));
        t.setAttribute("customer", customer);
        t.setAttribute("status", "open");
        t.setAttribute("priority", "P3");
        t.setAttribute("created", now);
        Util.appendText(t, "subject", subject);
        Util.appendText(t, "assignee", "Service Desk");
        Element msg = Util.appendText(t, "message", message);
        msg.setAttribute("author", author);
        msg.setAttribute("time", now);
        if (!actorRef.isEmpty()) {
            msg.setAttribute("actor", actorRef);
        }
        support.appendChild(t);
        store.snapshotBaseline();
        return Map.of("ticket", ticketDetail(crm, t));
    }

    // ------------------------------------------------------------------------------------------ stats, audit

    Map<String, Object> stats(Document crm) {
        Map<String, Object> m = new LinkedHashMap<>();
        m.put("customers", Xpath.elements(crm, "/crm/customers/customer").size());
        m.put("active_customers", Xpath.elements(crm, "/crm/customers/customer[@status='active']").size());
        m.put("active_projects", Xpath.elements(crm,
                "/crm/portfolio/project[@status='active' and @classification='internal']").size());
        m.put("open_tickets", Xpath.elements(crm, "/crm/support/ticket[@status='open']").size());
        return m;
    }

    private static Map<String, Object> event(Element e) {
        Map<String, Object> m = new LinkedHashMap<>();
        m.put("seq", Util.number(e.getAttribute("seq")));
        m.put("time", e.getAttribute("time"));
        m.put("actor", e.getAttribute("actor"));
        m.put("action", e.getAttribute("action"));
        m.put("ip", e.getAttribute("ip"));
        m.put("detail", e.getAttribute("detail"));
        return m;
    }

    Map<String, Object> audit(Document audit, Map<String, Object> params) {
        int limit = integer(params, "limit", 50, 1, 500);
        List<Element> events = Util.children(audit.getDocumentElement(), "event");
        List<Map<String, Object>> out = new ArrayList<>();
        for (int i = events.size() - 1; i >= 0 && out.size() < limit; i--) {
            out.add(event(events.get(i)));
        }
        return Map.of("events", out);
    }

    Map<String, Object> auditAppend(Document audit, Map<String, Object> params) {
        String action = str(params, "action", 64);
        if (action.isEmpty()) {
            throw new OpError("validation", "An action is required.");
        }
        Element root = audit.getDocumentElement();
        List<Element> events = Util.children(root, "event");
        Element e = audit.createElement("event");
        e.setAttribute("seq", String.valueOf(Util.maxSuffix(events, "seq", "") + 1));
        e.setAttribute("time", Util.now());
        e.setAttribute("actor", str(params, "actor", 64));
        e.setAttribute("action", action);
        e.setAttribute("ip", str(params, "ip", 64));
        String detail = str(params, "detail", 512);
        if (!detail.isEmpty()) {
            e.setAttribute("detail", detail);
        }
        root.appendChild(e);
        for (int i = 0; i < events.size() + 1 - MAX_AUDIT_EVENTS; i++) {
            root.removeChild(events.get(i));
        }
        store.snapshotBaseline();
        return Map.of("event", event(e));
    }
}
