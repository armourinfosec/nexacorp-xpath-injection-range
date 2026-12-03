package com.nexacorp.crm;

import com.nexacorp.crm.labs.AccountSearch;
import com.nexacorp.crm.labs.BillingStatement;
import com.nexacorp.crm.labs.CustomerSearch;
import com.nexacorp.crm.labs.CreditCheck;
import com.nexacorp.crm.labs.CreditEscalation;
import com.nexacorp.crm.labs.CustomerSignIn;
import com.nexacorp.crm.labs.FacilityFinder;
import com.nexacorp.crm.labs.ForecastDigests;
import com.nexacorp.crm.labs.InvoiceSummary;
import com.nexacorp.crm.labs.InvoiceTotal;
import com.nexacorp.crm.labs.LegacyBalance;
import com.nexacorp.crm.labs.PartnerLogin;
import com.nexacorp.crm.labs.PartnerPinSignIn;
import com.nexacorp.crm.labs.PasswordRecovery;
import com.nexacorp.crm.labs.ProjectFilter;
import com.nexacorp.crm.labs.RemittanceImport;
import com.nexacorp.crm.labs.ReportBuilder;
import com.nexacorp.crm.labs.ResellerDesk;
import com.nexacorp.crm.labs.ResellerClients;
import com.nexacorp.crm.labs.RevenueAnalytics;
import com.nexacorp.crm.labs.Statements;
import com.nexacorp.crm.labs.TerritoryPipeline;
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
        // API labs (PLAN §13)
        m.put("rest.partner_session", new Op(LabStore.REST_PARTNER_PIN, PartnerPinSignIn::session));
        m.put("rest.customer_balance", new Op(LabStore.REST_LEGACY_BALANCE, LegacyBalance::current));
        m.put("rest.v1_customer_balance", new Op(LabStore.REST_LEGACY_BALANCE, LegacyBalance::v1));
        m.put("rest.territory_get", new Op(LabStore.REST_TERRITORY, TerritoryPipeline::get));
        m.put("rest.territory_set", new Op(LabStore.REST_TERRITORY, TerritoryPipeline::set));
        m.put("rest.my_pipeline", new Op(LabStore.REST_TERRITORY, TerritoryPipeline::pipeline));
        m.put("soap.billing_statement", new Op(LabStore.SOAP_BILLING, BillingStatement::statement));
        m.put("soap.accounts_invoice_total", new Op(LabStore.SOAP_FAULT_DETAIL, InvoiceTotal::invoiceTotal));
        m.put("soap.accounts_search", new Op(LabStore.SOAP_NAMESPACE_GUARD, AccountSearch::search));
        m.put("soap.accounts_release_escrow", new Op(LabStore.SOAP_NAMESPACE_GUARD, AccountSearch::releaseEscrow));
        m.put("gql.partner_login", new Op(LabStore.GQL_PARTNER_LOGIN, PartnerLogin::login));
        m.put("gql.partner_account", new Op(LabStore.GQL_PARTNER_LOGIN, PartnerLogin::account));
        m.put("gql.partner_invoices", new Op(LabStore.GQL_PARTNER_SUGGESTIONS, InvoiceSummary::invoices));
        m.put("gql.invoice_summary", new Op(LabStore.GQL_PARTNER_SUGGESTIONS, InvoiceSummary::summary));
        // Very Hard and Insane labs (PLAN §14)
        m.put("rest.customer_statements", new Op(LabStore.REST_VH_STATEMENTS, Statements::statements));
        m.put("integrations.clients", new Op(LabStore.REST_INS_RESELLER, ResellerClients::clients));
        m.put("rest.oauth_token", new Op(LabStore.REST_INS_RESELLER, ResellerClients::token));
        m.put("rest.partner_admin_accounts", new Op(LabStore.REST_INS_RESELLER, ResellerClients::accounts));
        m.put("digests.list", new Op(LabStore.REST_INS_DIGESTS, ForecastDigests::list));
        m.put("digests.preview", new Op(LabStore.REST_INS_DIGESTS, ForecastDigests::preview));
        m.put("rest.digests_list", new Op(LabStore.REST_INS_DIGESTS, ForecastDigests::listRest));
        m.put("rest.digest_create", new Op(LabStore.REST_INS_DIGESTS, ForecastDigests::create));
        m.put("rest.v1_digest_save", new Op(LabStore.REST_INS_DIGESTS, ForecastDigests::v1Save));
        m.put("rest.forecast_unlock", new Op(LabStore.REST_INS_DIGESTS, ForecastDigests::unlock));
        m.put("soap.treasury_find_facility", new Op(LabStore.SOAP_VH_FACILITY, FacilityFinder::find));
        m.put("soap.treasury_release_facility", new Op(LabStore.SOAP_VH_FACILITY, FacilityFinder::release));
        m.put("credit.overview", new Op(LabStore.SOAP_INS_CREDIT, CreditEscalation::overview));
        m.put("credit.file", new Op(LabStore.SOAP_INS_CREDIT, CreditEscalation::file));
        m.put("soap.credit_list_overdue", new Op(LabStore.SOAP_INS_CREDIT, CreditEscalation::listOverdue));
        m.put("soap.credit_escalation_summary", new Op(LabStore.SOAP_INS_CREDIT,
                CreditEscalation::escalationSummary));
        m.put("gql.credit_check", new Op(LabStore.GQL_VH_CREDIT, CreditCheck::check));
        m.put("gql.credit_notes", new Op(LabStore.GQL_VH_CREDIT, CreditCheck::notes));
        m.put("gql.file_claim", new Op(LabStore.GQL_VH_CREDIT, CreditCheck::claim));
        m.put("gql.import_remittance", new Op(LabStore.GQL_VH_REMITTANCE, RemittanceImport::check));
        m.put("channel.partners", new Op(LabStore.GQL_INS_RESELLER, ResellerDesk::partners));
        m.put("gql.impersonate_reseller", new Op(LabStore.GQL_INS_RESELLER, ResellerDesk::impersonate));
        m.put("gql.reseller_accounts", new Op(LabStore.GQL_INS_RESELLER, ResellerDesk::accounts));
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
            meta.put("error_kind", error == null ? c.errorKind() : error.kind());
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
