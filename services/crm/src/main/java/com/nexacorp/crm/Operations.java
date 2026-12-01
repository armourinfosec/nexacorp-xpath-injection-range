package com.nexacorp.crm;

import com.nexacorp.crm.labs.CustomerSearch;
import com.nexacorp.crm.labs.CustomerSignIn;
import com.nexacorp.crm.labs.PasswordRecovery;
import com.nexacorp.crm.labs.ProjectFilter;
import com.nexacorp.crm.labs.ReportBuilder;
import com.nexacorp.crm.labs.RevenueAnalytics;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/** The op → lab map and the dispatcher for POST /v1/ops/<op>. */
public final class Operations {

    interface Handler {
        Map<String, Object> run(Call c) throws Exception;
    }

    record Op(String lab, Handler handler) {
    }

    /** op → lab id. The portal only ever sees op names; a test checks this map against the manifests. */
    public static final Map<String, String> OP_LABS;
    private static final Map<String, Op> OPS;

    static {
        Map<String, Op> m = new LinkedHashMap<>();
        m.put("portal.signin", new Op(LabStore.AUTH_CUSTOMER_PORTAL, CustomerSignIn::signin));
        m.put("projects.list", new Op(LabStore.PROJECT_YEAR_FILTER, ProjectFilter::list));
        m.put("customers.search", new Op(LabStore.CUSTOMER_SEARCH, CustomerSearch::search));
        m.put("analytics.segment_revenue", new Op(LabStore.REVENUE_ANALYTICS, RevenueAnalytics::segmentRevenue));
        m.put("portal.request_recovery", new Op(LabStore.PASSWORD_RECOVERY, PasswordRecovery::requestRecovery));
        m.put("portal.recover", new Op(LabStore.PASSWORD_RECOVERY, PasswordRecovery::recover));
        m.put("reports.list", new Op(LabStore.REPORT_BUILDER, ReportBuilder::list));
        m.put("reports.create", new Op(LabStore.REPORT_BUILDER, ReportBuilder::create));
        m.put("reports.get", new Op(LabStore.REPORT_BUILDER, ReportBuilder::get));
        m.put("reports.run", new Op(LabStore.REPORT_BUILDER, ReportBuilder::run));
        m.put("reports.run_view", new Op(LabStore.REPORT_BUILDER, ReportBuilder::runView));
        OPS = Collections.unmodifiableMap(m);
        Map<String, String> labs = new LinkedHashMap<>();
        m.forEach((op, def) -> labs.put(op, def.lab()));
        OP_LABS = Collections.unmodifiableMap(labs);
    }

    private final LabStore store;

    public Operations(LabStore store) {
        this.store = store;
    }

    public boolean exists(String op) {
        return OPS.containsKey(op);
    }

    /** Runs one operation; body is {"params": {...}, "actor": {...} | null, "request_ref": "..."}. */
    public Map<String, Object> run(String op, Map<String, Object> body) {
        Op def = OPS.get(op);
        LabStore.Lab lab = store.lab(def.lab());
        Map<String, Object> params = asMap(body.get("params"));
        Actor actor = Actor.from(body.get("actor"));
        long start = System.nanoTime();
        lab.lock().lock();
        try {
            Call c = new Call(op, store, lab, params, actor);
            Map<String, Object> result = null;
            OpError error = null;
            try {
                result = def.handler().run(c);
            } catch (OpError e) {
                error = e;
            } catch (Exception e) {
                Log.error("op " + op + " failed", e);
                error = new OpError("internal", "Something went wrong on our side.");
            }
            Map<String, Object> meta = new LinkedHashMap<>();
            meta.put("op", op);
            meta.put("mode", c.reportedMode());
            meta.put("selected", error == null ? List.copyOf(c.selected()) : List.of());
            meta.put("count", error == null ? c.selected().size() : 0);
            meta.put("elapsed_ms", (System.nanoTime() - start) / 1_000_000);
            meta.put("error_kind", error == null ? null : error.kind());
            meta.put("expression", c.expression());
            meta.put("event", error == null ? c.event() : null);
            if (c.trigger() != null) {
                meta.put("trigger", c.trigger());
            }
            Map<String, Object> response = new LinkedHashMap<>();
            response.put("ok", error == null);
            if (error == null) {
                response.put("result", result);
            } else {
                Map<String, Object> err = new LinkedHashMap<>();
                err.put("kind", error.kind());
                err.put("message", error.getMessage());
                if (error.detail() != null) {
                    err.put("detail", error.detail());
                }
                response.put("error", err);
                if (!"validation".equals(error.kind())) {
                    Log.info("op " + op + " (" + c.mode() + ") " + error.kind());
                }
            }
            response.put("meta", meta);
            return response;
        } finally {
            lab.lock().unlock();
        }
    }

    @SuppressWarnings("unchecked")
    static Map<String, Object> asMap(Object o) {
        return o instanceof Map<?, ?> m ? (Map<String, Object>) m : Map.of();
    }
}
