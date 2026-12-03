package com.nexacorp.crm;

import com.nexacorp.crm.labs.Soap;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.InetSocketAddress;
import java.net.Socket;
import java.net.URI;
import java.nio.channels.ServerSocketChannel;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.security.SecureRandom;
import java.time.Instant;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Comparator;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Objects;
import java.util.Set;
import java.util.TreeMap;
import java.util.stream.Stream;
import javax.xml.XMLConstants;
import javax.xml.namespace.QName;
import javax.xml.parsers.DocumentBuilderFactory;
import javax.xml.xpath.XPathConstants;
import javax.xml.xpath.XPathExpressionException;
import org.w3c.dom.Document;
import org.w3c.dom.Element;
import org.w3c.dom.NodeList;

/**
 * Self-tests of the crm service, runnable on any JDK 21+ host and inside the image (/opt/crm/run-tests).
 * Exit code 0 when every test passes. Datasets come from DATA_DIR / LABS_DIR, or from the repository when
 * those are not set; state goes to a fresh temporary directory.
 */
public final class RunTests {
    static final String PASSWORD = "NexaCorp!2026";
    static final String SERVICE_KEY = "test-service-key";
    static final String CONTROL_KEY = "test-control-key";
    static final String VULN = Config.VULNERABLE;
    static final String SECURE = Config.SECURE;
    static final List<String> MODES = List.of(VULN, SECURE);
    static final SecureRandom RANDOM = new SecureRandom();
    static final String SIGNIN_FAILED = "We couldn't sign you in. Check your e-mail address and password.";
    static final String FAILED_PARTNER = "The e-mail address or PIN is incorrect.";

    static final Map<String, Object> LEO = actor("U1120", "employee", "employee", "crm-read", "analytics",
            "report-author");
    static final Map<String, Object> JORDAN = actor("U1104", "employee", "employee");
    static final Map<String, Object> EXECUTIVE = actor("U1001", "employee", "employee", "manager", "executive");
    static final Map<String, Object> OTHER_AUTHOR = actor("U1021", "employee", "employee", "crm-read",
            "report-author");

    private int passed;
    private int failed;
    private int skipped;
    private final List<String> failures = new ArrayList<>();
    private final List<String> skips = new ArrayList<>();
    private final Map<String, String> notes = new TreeMap<>();
    private final Set<String> seedValues = new LinkedHashSet<>();

    private final Path appDir;
    private final Path dataDir;
    private final Path labsDir;
    private final Path stateDir;
    private final Config config;
    private LabStore store;
    private Operations ops;
    private DataQueries data;

    RunTests() throws IOException {
        Path[] dirs = locateDatasets();
        dataDir = dirs[0];
        labsDir = dirs[1];
        appDir = dirs[2];
        stateDir = Files.createTempDirectory("crm-test-state");
        config = new Config(SERVICE_KEY, CONTROL_KEY, PASSWORD, VULN, dataDir, labsDir, stateDir);
    }

    public static void main(String[] args) throws Exception {
        Log.quiet(true);
        RunTests t = new RunTests();
        System.out.println("crm self-tests on java " + System.getProperty("java.version") + " ("
                + System.getProperty("java.vendor") + ")");
        System.out.println("datasets: " + t.dataDir + " and " + t.labsDir);
        try {
            t.runAll();
        } finally {
            t.cleanup();
        }
        System.out.println();
        System.out.println("Observations:");
        t.notes.forEach((k, v) -> System.out.println("  " + k + ": " + v));
        System.out.println();
        if (t.failed == 0 && t.skipped == 0) {
            System.out.println("ALL " + t.passed + " TESTS PASSED");
        } else {
            System.out.println(t.failed + " FAILED, " + t.skipped + " SKIPPED, " + t.passed + " passed");
            t.failures.forEach(f -> System.out.println("  - failed: " + f));
            t.skips.forEach(s -> System.out.println("  - skipped: " + s));
        }
        // Machine-readable line read by ./nexacorp test (tools/test_summary.py).
        System.out.println("RESULT: passed=" + t.passed + " failed=" + t.failed + " skipped=" + t.skipped);
        System.exit(t.failed == 0 ? 0 : 1);
    }

    void runAll() throws Exception {
        store = new LabStore(config);
        ops = new Operations(store);
        data = new DataQueries(store);
        section("Engine and JAXP probes");
        engineTests();
        section("Hardened XML parser");
        parserTests();
        section("AUTH-02 auth-customer-portal (portal.signin)");
        signInTests();
        section("INJ-03 basic-project-year-filter (projects.list)");
        projectTests();
        section("EXT-02 extract-customer-search-union (customers.search)");
        searchTests();
        section("ERR-01 error-revenue-analytics (analytics.segment_revenue)");
        analyticsTests();
        section("ERR-02 error-password-recovery (portal.request_recovery, portal.recover)");
        recoveryTests();
        section("SO-02 second-order-report-builder (reports.*, scheduler)");
        reportTests();
        section("API labs: REST-02, REST-04, REST-07 (rest.*)");
        restApiTests();
        section("API labs: SOAP-02, SOAP-05, SOAP-07 (soap.*)");
        soapApiTests();
        section("API labs: GQL-03, GQL-05 (gql.*, partner GraphQL)");
        graphqlTests();
        section("Hard labs: REST-VH-02, REST-INS-01, REST-INS-02 (PLAN §14)");
        hardRestTests();
        section("Hard labs: SOAP-VH-04, SOAP-INS-02 (PLAN §14)");
        hardSoapTests();
        section("Hard labs: GQL-VH-01, GQL-VH-03, GQL-INS-03 (PLAN §14)");
        hardGraphqlTests();
        section("State, seeds and snapshots");
        stateTests();
        section("Baseline data queries");
        dataTests();
        section("HTTP, control API and keys");
        httpTests();
        section("Manifests and source regions");
        manifestTests();
    }

    // ============================================================================================ framework

    interface Body {
        void run() throws Exception;
    }

    void section(String name) {
        System.out.println();
        System.out.println(name);
    }

    /** A test that could not run here. Counted and reported: ./nexacorp test is not green while anything is skipped. */
    void skip(String name, String reason) {
        skipped++;
        skips.add(name + " (" + reason + ")");
        System.out.println("  SKIP  " + name + " (" + reason + ")");
    }

    void test(String name, Body body) {
        try {
            body.run();
            passed++;
            System.out.println("  ok    " + name);
        } catch (Throwable t) {
            failed++;
            failures.add(name + ": " + t);
            System.out.println("  FAIL  " + name);
            System.out.println("        " + t);
        }
    }

    static void check(boolean condition, String message) {
        if (!condition) {
            throw new AssertionError(message);
        }
    }

    static void eq(Object expected, Object actual, String message) {
        if (!Objects.equals(expected, actual)) {
            throw new AssertionError(message + ": expected <" + expected + "> but was <" + actual + ">");
        }
    }

    static void has(String haystack, String needle, String message) {
        if (haystack == null || !haystack.contains(needle)) {
            throw new AssertionError(message + ": <" + needle + "> not found in <" + haystack + ">");
        }
    }

    static void lacks(String haystack, String needle, String message) {
        if (haystack != null && haystack.contains(needle)) {
            throw new AssertionError(message + ": <" + needle + "> unexpectedly found");
        }
    }

    // ============================================================================================ helpers

    static Map<String, Object> actor(String id, String kind, String... roles) {
        Map<String, Object> m = new LinkedHashMap<>();
        m.put("id", id);
        m.put("kind", kind);
        m.put("roles", List.of(roles));
        return m;
    }

    static Map<String, Object> p(Object... kv) {
        Map<String, Object> m = new LinkedHashMap<>();
        for (int i = 0; i < kv.length; i += 2) {
            m.put((String) kv[i], kv[i + 1]);
        }
        return m;
    }

    /** Runs an op through the dispatcher and round-trips the response through the JSON writer and reader. */
    Map<String, Object> op(String op, Map<String, Object> params, Map<String, Object> actor) throws Exception {
        Map<String, Object> body = new LinkedHashMap<>();
        body.put("params", params);
        body.put("actor", actor);
        body.put("request_ref", "t-" + RANDOM.nextInt(1_000_000));
        return map(Json.parse(Json.write(ops.run(op, body))));
    }

    Map<String, Object> query(String q, Map<String, Object> params) throws Exception {
        return map(Json.parse(Json.write(data.run(q, p("params", params, "actor", null)))));
    }

    @SuppressWarnings("unchecked")
    static Map<String, Object> map(Object o) {
        if (!(o instanceof Map<?, ?>)) {
            throw new AssertionError("expected an object, got " + o);
        }
        return (Map<String, Object>) o;
    }

    @SuppressWarnings("unchecked")
    static List<Object> list(Object o) {
        if (!(o instanceof List<?>)) {
            throw new AssertionError("expected an array, got " + o);
        }
        return (List<Object>) o;
    }

    static Map<String, Object> ok(Map<String, Object> r) {
        if (!Boolean.TRUE.equals(r.get("ok"))) {
            throw new AssertionError("expected ok, got " + Json.write(r));
        }
        return map(r.get("result"));
    }

    /** An op error: checks error.kind and meta.error_kind. */
    static Map<String, Object> err(Map<String, Object> r, String kind) {
        if (!Boolean.FALSE.equals(r.get("ok"))) {
            throw new AssertionError("expected error " + kind + ", got " + Json.write(r));
        }
        Map<String, Object> e = map(r.get("error"));
        eq(kind, e.get("kind"), "error kind");
        eq(kind, meta(r).get("error_kind"), "meta.error_kind");
        return e;
    }

    /** A data-query error (no meta). */
    static Map<String, Object> dataErr(Map<String, Object> r, String kind) {
        if (!Boolean.FALSE.equals(r.get("ok"))) {
            throw new AssertionError("expected error " + kind + ", got " + Json.write(r));
        }
        eq(kind, map(r.get("error")).get("kind"), "error kind");
        return r;
    }

    static Map<String, Object> meta(Map<String, Object> r) {
        return map(r.get("meta"));
    }

    static List<Object> selected(Map<String, Object> r) {
        return list(meta(r).get("selected"));
    }

    static String ids(List<Object> rows) {
        List<String> out = new ArrayList<>();
        for (Object o : rows) {
            out.add(String.valueOf(map(o).get("id")));
        }
        return String.join(",", out);
    }

    static String random(String alphabet, int n) {
        StringBuilder sb = new StringBuilder();
        for (int i = 0; i < n; i++) {
            sb.append(alphabet.charAt(RANDOM.nextInt(alphabet.length())));
        }
        return sb.toString();
    }

    void mode(String lab, String mode) {
        store.setMode(lab, mode);
    }

    void reset(String lab, Map<String, String> seed) throws IOException {
        for (String v : seed.values()) {
            seedValues.add(v);
            seedValues.add(Util.sha256Hex(v));
        }
        store.reset(lab, seed);
    }

    Document doc(String lab) {
        return store.lab(lab).doc();
    }

    static Object evaluate(Document doc, String expression, QName type) throws XPathExpressionException {
        return Xpath.create().evaluate(expression, doc, type);
    }

    /** The JAXP error message for an expression (the cause's message), or null when it evaluates. */
    static String probeError(Document doc, String expression) {
        return probe(doc, expression, XPathConstants.NODESET);
    }

    static String probeNumberError(Document doc, String expression) {
        return probe(doc, expression, XPathConstants.NUMBER);
    }

    private static String probe(Document doc, String expression, QName type) {
        try {
            Xpath.create().evaluate(expression, doc, type);
            return null;
        } catch (XPathExpressionException e) {
            return e.getCause() != null ? e.getCause().getMessage() : e.getMessage();
        }
    }

    // ============================================================================================ engine

    void engineTests() {
        Document portal = doc(LabStore.AUTH_CUSTOMER_PORTAL);
        Document crm = doc(LabStore.CUSTOMER_SEARCH);
        test("XPath comes from the JDK's built-in JAXP with secure processing on", () -> {
            eq("com.sun.org.apache.xpath.internal.jaxp.XPathFactoryImpl", Xpath.implementation(), "implementation");
            check(Xpath.secureProcessing(), "FEATURE_SECURE_PROCESSING must be on");
            notes.put("java.version", System.getProperty("java.version"));
            notes.put("java.runtime.version", System.getProperty("java.runtime.version"));
            notes.put("XPathFactory", Xpath.implementation());
        });
        test("precedence: ' or '1'='1 followed by 'and' selects nothing; ' or 1=1 or 'a'='b selects all 40", () -> {
            double none = (Double) evaluate(portal, "count(/crm/portal-accounts/account[email='' or '1'='1' "
                    + "and password-hash='x' and @status='active'])", XPathConstants.NUMBER);
            eq(0.0, none, "classic payload");
            double all = (Double) evaluate(portal, "count(/crm/portal-accounts/account[email='' or 1=1 or 'a'='b' "
                    + "and password-hash='x' and @status='active'])", XPathConstants.NUMBER);
            eq(40.0, all, "or 1=1 or");
        });
        test("short-circuit: count('e') fails at run time only when the left side is true", () -> {
            String msg = probeError(portal, "/crm/portal-accounts/account[1=1 and count('e')]");
            eq("Can not convert #STRING to a NodeList!", msg, "true and count('e')");
            notes.put("short-circuit error", msg);
            eq(null, probeError(portal, "/crm/portal-accounts/account[1=2 and count('e')]"), "false and count('e')");
        });
        test("syntax errors: 'Expected ], but found:' and 'misquoted literal... expected single quote!'", () -> {
            String bracket = probeError(crm, "/crm/customers/customer[@segment='Gold' x]");
            has(bracket, "Expected ], but found:", "bracket message");
            String quote = probeError(crm, "/crm/customers/customer[@segment=''' and @status='active']");
            eq("misquoted literal... expected single quote!", quote, "quote message");
            notes.put("bracket error", bracket);
            notes.put("quote error", quote);
        });
        test("XPath 1.0 only: lower-case() is not a function", () -> {
            String msg = probeError(crm, "/crm/customers/customer[lower-case(name)='x']");
            has(msg, "Could not find function: lower-case", "lower-case");
            notes.put("XPath 2.0 function", msg);
        });
        test("NumberFormatException echoes the text: For input string: \"...\"", () -> {
            try {
                Double.parseDouble("TRF-ABC123");
                throw new AssertionError("no exception");
            } catch (NumberFormatException e) {
                eq("For input string: \"TRF-ABC123\"", e.getMessage(), "message");
                notes.put("NumberFormatException", e.toString());
            }
        });
        test("operator limit: 100 operators pass, 101 fail with JAXP0801002", () -> {
            eq(null, probeNumberError(crm, "1" + "+1".repeat(100)), "100 operators");
            String msg = probeNumberError(crm, "1" + "+1".repeat(101));
            has(msg, "JAXP0801002", "101 operators");
            notes.put("operator limit", msg);
        });
        test("group limit: 10 groups pass, 11 fail with JAXP0801001", () -> {
            eq(null, probeNumberError(crm, "(".repeat(10) + "1" + ")".repeat(10)), "10 groups");
            String msg = probeNumberError(crm, "(".repeat(11) + "1" + ")".repeat(11));
            has(msg, "JAXP0801001", "11 groups");
            notes.put("group limit", msg);
        });
        test("variable binding: the classic payload bound as $v selects nothing", () -> {
            NodeList nl = (NodeList) Xpath.create(Map.of("v", "' or 1=1 or 'a'='b"))
                    .evaluate("/crm/portal-accounts/account[email=$v]", portal, XPathConstants.NODESET);
            eq(0, nl.getLength(), "bound payload");
        });
    }

    // ============================================================================================ API labs (REST)

    static Map<String, Object> jsonBody(Map<String, Object> result) throws Exception {
        return map(Json.parse((String) result.get("body")));
    }

    void restApiTests() throws Exception {
        Map<String, Object> jordan = actor("U1104", "employee", "employee");
        Map<String, Object> emily = actor("U1107", "employee", "employee");

        String pinLab = LabStore.REST_PARTNER_PIN;
        String pin = String.valueOf(100000 + RANDOM.nextInt(899999));
        reset(pinLab, Map.of("pin", pin));
        String typed = "{\"account\": 10469, \"pin\": " + pin + "}";
        String stringPin = "{\"account\": 10469, \"pin\": \"0 or number='CA-10469'\"}";
        test("REST-02 parity: the right integer PIN signs in as PA-0469 in both modes; a wrong one fails", () -> {
            for (String m : MODES) {
                mode(pinLab, m);
                Map<String, Object> r = op("rest.partner_session", p("body", typed), null);
                eq("PA-0469", map(ok(r).get("account")).get("id"), m);
                eq(Map.of("type", "session.issued", "object", "PA-0469"), meta(r).get("event"), m + " event");
                err(op("rest.partner_session", p("body", "{\"account\": 10469, \"pin\": 1}"), null),
                        "invalid_credentials");
            }
        });
        mode(pinLab, VULN);
        test("REST-02 vulnerable: a string PIN is pasted unquoted and signs in as PA-0469", () -> {
            Map<String, Object> r = op("rest.partner_session", p("body", stringPin), null);
            eq("PA-0469", map(ok(r).get("account")).get("id"), "account");
            has((String) meta(r).get("expression"), "api-access/@pin=0 or number='CA-10469'", "expression");
        });
        mode(pinLab, SECURE);
        test("REST-02 secure: a string PIN is refused as the wrong type", () -> {
            err(op("rest.partner_session", p("body", stringPin), null), "validation");
            has((String) meta(op("rest.partner_session", p("body", typed), null)).get("expression"), "$pin", "bound");
        });

        String balLab = LabStore.REST_LEGACY_BALANCE;
        String ref = "STL-" + random(Util.CODE_ALPHABET, 10);
        reset(balLab, Map.of("settlement_ref", ref));
        String union = "x']/billing/annual-value | /crm/integrations/payments/settlement/@account-ref"
                + " | /crm/customers/customer[@id='x";
        test("REST-04 parity: v2 and v1 return the balance of C-20402 in both modes", () -> {
            for (String m : MODES) {
                mode(balLab, m);
                eq(26500L, jsonBody(ok(op("rest.customer_balance", p("id", "C-20402"), jordan))).get("annual_value"), m);
                eq(26500L, jsonBody(ok(op("rest.v1_customer_balance", p("customer", "C-20402"), jordan)))
                        .get("annualValue"), m);
            }
        });
        mode(balLab, VULN);
        test("REST-04 vulnerable: v1's NumberFormatException message carries the settlement reference", () -> {
            Map<String, Object> r = op("rest.v1_customer_balance", p("customer", union), jordan);
            Map<String, Object> result = ok(r);
            eq(500L, ((Number) result.get("status")).longValue(), "status");
            has((String) result.get("body"), "For input string: \\\"" + ref + "\\\"", "message");
            eq("internal", meta(r).get("error_kind"), "error_kind");
            lacks(Json.write(ok(op("rest.customer_balance", p("id", union), jordan))), ref, "v2 is safe");
        });
        mode(balLab, SECURE);
        test("REST-04 secure: v1 validates the id and answers with a generic error", () -> {
            Map<String, Object> result = ok(op("rest.v1_customer_balance", p("customer", union), jordan));
            eq(404L, ((Number) result.get("status")).longValue(), "status");
            lacks((String) result.get("body"), ref, "no reference");
        });

        String terLab = LabStore.REST_TERRITORY;
        reset(terLab, Map.of());
        String poisoned = "{\"region\": \"NA' or @id='C-20555' or 'a'='b\"}";
        test("REST-07 parity: a valid territory lists its non-watch-list customers in both modes", () -> {
            for (String m : MODES) {
                reset(terLab, Map.of());
                mode(terLab, m);
                eq("NA", jsonBody(ok(op("rest.territory_set", p("body", "{\"region\": \"NA\"}"), jordan))).get("region"), m);
                Map<String, Object> r = op("rest.my_pipeline", p(), jordan);
                check(!selected(r).isEmpty() && !selected(r).contains("C-20555"), m + " pipeline " + selected(r));
                eq("UKI", jsonBody(ok(op("rest.territory_get", p(), emily))).get("region"), m + " other account");
            }
        });
        reset(terLab, Map.of());
        mode(terLab, VULN);
        test("REST-07 vulnerable: a stored territory rewrites the later pipeline query (second order)", () -> {
            ok(op("rest.territory_set", p("body", poisoned), jordan));
            Map<String, Object> r = op("rest.my_pipeline", p(), jordan);
            check(selected(r).contains("C-20555"), "C-20555 listed: " + selected(r));
        });
        reset(terLab, Map.of());
        mode(terLab, SECURE);
        test("REST-07 secure: the territory is refused when written and bound when read", () -> {
            Map<String, Object> result = ok(op("rest.territory_set", p("body", poisoned), jordan));
            eq(400L, ((Number) result.get("status")).longValue(), "status");
            Map<String, Object> r = op("rest.my_pipeline", p(), jordan);
            check(!selected(r).contains("C-20555"), "not listed");
        });
    }

    // ============================================================================================ API labs (SOAP)

    static final String ACC = "urn:nexacorp:accounts:2022";
    static final String BIL = "urn:nexacorp:billing:2024";
    static final String FENNWICK_BILLING = "accounts@fennwick-bakeries.example";

    static String envelope(String version, String header, String body) {
        String ns = "1.2".equals(version) ? Soap.SOAP12 : Soap.SOAP11;
        return "<?xml version=\"1.0\" encoding=\"utf-8\"?><soap:Envelope xmlns:soap=\"" + ns + "\">"
                + (header.isEmpty() ? "" : "<soap:Header>" + header + "</soap:Header>")
                + "<soap:Body>" + body + "</soap:Body></soap:Envelope>";
    }

    Map<String, Object> soapRaw(String op, String version, String envelope, Map<String, Object> actor) throws Exception {
        return op(op, p("envelope", envelope, "soap_version", version, "action", "urn:test#" + op), actor);
    }

    Map<String, Object> soap(String op, String header, String body, Map<String, Object> actor) throws Exception {
        return soapRaw(op, "1.1", envelope("1.1", header, body), actor);
    }

    static String token(String username, String password) {
        return "<wsse:Security xmlns:wsse=\"" + Soap.WSSE + "\"><wsse:UsernameToken><wsse:Username>" + xmlText(username)
                + "</wsse:Username><wsse:Password Type=\"" + Soap.PASSWORD_TEXT + "\">" + xmlText(password)
                + "</wsse:Password></wsse:UsernameToken></wsse:Security>";
    }

    static String xmlText(String s) {
        return s.replace("&", "&amp;").replace("<", "&lt;");
    }

    static int status(Map<String, Object> result) {
        return ((Number) result.get("status")).intValue();
    }

    static String body(Map<String, Object> result) {
        return (String) result.get("body");
    }

    /** A SOAP 1.1 fault reply: HTTP 500, the faultcode and the faultstring. */
    static String fault11(Map<String, Object> result, String code, String reason) {
        eq(500, status(result), "fault status");
        has(body(result), "<faultcode>soap:" + code + "</faultcode>", "faultcode");
        has(body(result), reason, "faultstring");
        eq("text/xml; charset=utf-8", result.get("content_type"), "content type");
        return body(result);
    }

    void soapApiTests() throws Exception {
        // ---------------------------------------------------------------------- SOAP-02 PartnerBilling
        String bill = LabStore.SOAP_BILLING;
        String svc07 = random("ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnpqrstuvwxyz23456789", 24);
        reset(bill, Map.of("password", svc07));
        String statement = "<bil:GetAccountStatement xmlns:bil=\"" + BIL + "\"><bil:period>2026</bil:period>"
                + "</bil:GetAccountStatement>";
        String injected = "treasury.export' or 'a'='b";
        test("SOAP-02 parity: Fennwick's integration and the treasury export sign in with their passwords in both modes", () -> {
            for (String m : MODES) {
                mode(bill, m);
                Map<String, Object> r = soap("soap.billing_statement", token(FENNWICK_BILLING, PASSWORD), statement, null);
                Map<String, Object> res = ok(r);
                eq(200, status(res), m + " status");
                has(body(res), "Fennwick Bakeries Ltd", m + " statement");
                has(body(res), "<bil:invoice ", m + " invoices");
                eq(Map.of("type", "session.issued", "object", "SVC-01"), meta(r).get("event"), m + " event");
                Map<String, Object> t = soap("soap.billing_statement", token("treasury.export", svc07), statement, null);
                eq(Map.of("type", "session.issued", "object", "SVC-07"), meta(t).get("event"), m + " SVC-07");
                Map<String, Object> wrong = soap("soap.billing_statement", token(FENNWICK_BILLING, "nope"), statement, null);
                fault11(ok(wrong), "Client", "could not be authenticated");
                eq(null, meta(wrong).get("event"), m + " no event");
            }
        });
        mode(bill, VULN);
        test("SOAP-02 vulnerable: a Username with or 'a'='b authenticates as SVC-07 without its password", () -> {
            Map<String, Object> r = soap("soap.billing_statement", token(injected, "x"), statement, null);
            Map<String, Object> res = ok(r);
            eq(200, status(res), "status");
            has(body(res), "treasury.export", "account");
            has(body(res), "<bil:receivable ", "treasury statement");
            eq(Map.of("type", "session.issued", "object", "SVC-07"), meta(r).get("event"), "event");
            has((String) meta(r).get("expression"), "username='treasury.export' or 'a'='b' and password-hash=", "expr");
        });
        mode(bill, SECURE);
        test("SOAP-02 secure: the same Username is bound and fails; no session is issued", () -> {
            Map<String, Object> r = soap("soap.billing_statement", token(injected, "x"), statement, null);
            fault11(ok(r), "Client", "could not be authenticated");
            eq(null, meta(r).get("event"), "event");
            has((String) meta(r).get("expression"), "$username", "bound");
        });
        test("SOAP-02 header rules: a missing token and PasswordDigest are refused in both modes", () -> {
            for (String m : MODES) {
                mode(bill, m);
                fault11(ok(soap("soap.billing_statement", "", statement, null)), "Client", "UsernameToken is required");
                String digest = token(FENNWICK_BILLING, PASSWORD).replace(Soap.PASSWORD_TEXT,
                        Soap.PASSWORD_TEXT.replace("PasswordText", "PasswordDigest"));
                fault11(ok(soap("soap.billing_statement", digest, statement, null)), "Client", "PasswordText");
            }
        });
        test("SOAP envelopes: a DOCTYPE is refused in both modes (1.1: 500 Client; 1.2: 400 Sender)", () -> {
            String dtd = "<?xml version=\"1.0\"?><!DOCTYPE x [<!ENTITY e SYSTEM \"file:///etc/passwd\">]>"
                    + envelope("1.1", token(FENNWICK_BILLING, PASSWORD), statement.replace("2026", "&e;"));
            for (String m : MODES) {
                mode(bill, m);
                Map<String, Object> r = soapRaw("soap.billing_statement", "1.1", dtd, null);
                String text = fault11(ok(r), "Client", "The message could not be parsed.");
                lacks(text, "root:", m + " no file");
                eq(null, meta(r).get("event"), m + " no event");
                Map<String, Object> r12 = ok(soapRaw("soap.billing_statement", "1.2",
                        dtd.replace(Soap.SOAP11, Soap.SOAP12), null));
                eq(400, status(r12), m + " 1.2 status");
                has(body(r12), "<soap:Value>soap:Sender</soap:Value>", m + " 1.2 code");
                eq("application/soap+xml; charset=utf-8", r12.get("content_type"), m + " 1.2 type");
            }
        });
        test("SOAP envelopes: a 1.1 envelope sent as SOAP 1.2 is a VersionMismatch; 1.2 works end to end", () -> {
            mode(bill, VULN);
            Map<String, Object> r = ok(soapRaw("soap.billing_statement", "1.2",
                    envelope("1.1", token(FENNWICK_BILLING, PASSWORD), statement), null));
            eq(500, status(r), "status");
            has(body(r), "<soap:Value>soap:VersionMismatch</soap:Value>", "code");
            Map<String, Object> ok12 = ok(soapRaw("soap.billing_statement", "1.2",
                    envelope("1.2", token(FENNWICK_BILLING, PASSWORD), statement), null));
            eq(200, status(ok12), "1.2 status");
            has(body(ok12), Soap.SOAP12, "1.2 envelope");
            Map<String, Object> wrongOp = ok(soap("soap.billing_statement", token(FENNWICK_BILLING, PASSWORD),
                    "<bil:Other xmlns:bil=\"" + BIL + "\"/>", null));
            fault11(wrongOp, "Client", "does not match the SOAPAction");
        });
        test("SOAP-02 the published integration's hash is set from LAB_ACCOUNT_PASSWORD on load", () -> {
            Element published = Xpath.element(doc(bill),
                    "/crm/integrations/service-accounts/account[@published='true']");
            eq(Util.sha256Hex(PASSWORD), Util.childText(published, "password-hash"), "hash");
            eq(FENNWICK_BILLING, Util.childText(published, "username"), "username");
        });

        // ---------------------------------------------------------------------- SOAP-05 GetInvoiceTotal
        String totals = LabStore.SOAP_FAULT_DETAIL;
        String ref = "TRF-" + random(Util.CODE_ALPHABET, 10);
        reset(totals, Map.of("facility_reference", ref));
        java.util.function.Function<String, String> total = st -> "<acc:GetInvoiceTotal xmlns:acc=\"" + ACC
                + "\"><acc:customerId>C-20402</acc:customerId><acc:status>" + xmlText(st)
                + "</acc:status></acc:GetInvoiceTotal>";
        String union = "x']/@amount | /crm/finance/treasury/facility/@reference | /x[@y='";
        test("SOAP-05 parity: the paid total of C-20402 is 6475.03 over 3 invoices in both modes", () -> {
            for (String m : MODES) {
                mode(totals, m);
                Map<String, Object> res = ok(soap("soap.accounts_invoice_total", "", total.apply("paid"), JORDAN));
                eq(200, status(res), m + " status");
                has(body(res), "<acc:total currency=\"GBP\">6475.03</acc:total>", m + " total");
                has(body(res), "<acc:invoiceCount>3</acc:invoiceCount>", m + " count");
                fault11(ok(soap("soap.accounts_invoice_total", "", total.apply("paid").replace("C-20402", "C-1"),
                        JORDAN)), "Client", "customerId is a customer id");
            }
        });
        mode(totals, VULN);
        test("SOAP-05 vulnerable: a quote gives a QueryFault; a union puts the facility reference in the detail", () -> {
            String quote = fault11(ok(soap("soap.accounts_invoice_total", "", total.apply("paid'"), JORDAN)),
                    "Server", "Invoice total could not be calculated.");
            has(quote, "misquoted literal", "query fault message");
            Map<String, Object> r = soap("soap.accounts_invoice_total", "", total.apply(union), JORDAN);
            String text = fault11(ok(r), "Server", "Invoice total could not be calculated.");
            has(text, "<acc:AmountConversionFault", "detail");
            has(text, "<acc:value>" + ref + "</acc:value>", "value in the detail");
            eq("internal", meta(r).get("error_kind"), "error kind");
        });
        mode(totals, SECURE);
        test("SOAP-05 secure: the status is checked against paid, open and overdue; nothing leaks", () -> {
            Map<String, Object> r = soap("soap.accounts_invoice_total", "", total.apply(union), JORDAN);
            String text = fault11(ok(r), "Client", "status is paid, open or overdue.");
            lacks(text, ref, "no reference");
            lacks(text, "<detail>", "no detail");
        });

        // ---------------------------------------------------------------------- SOAP-07 SearchAccounts
        String guard = LabStore.SOAP_NAMESPACE_GUARD;
        String key = random(Util.CODE_ALPHABET, 8);
        reset(guard, Map.of("release_key", key));
        java.util.function.Function<String, String> search = name -> "<acc:SearchAccounts xmlns:acc=\"" + ACC
                + "\"><acc:criteria><acc:companyName>" + xmlText(name) + "</acc:companyName></acc:criteria>"
                + "</acc:SearchAccounts>";
        java.util.function.Function<String, String> foreign = name -> "<acc:SearchAccounts xmlns:acc=\"" + ACC
                + "\"><acc:criteria><x:companyName xmlns:x=\"urn:example:any\">" + xmlText(name)
                + "</x:companyName></acc:criteria></acc:SearchAccounts>";
        java.util.function.Function<String, String> release = k -> "<acc:ReleaseEscrow xmlns:acc=\"" + ACC
                + "\"><acc:reference>ESC-2026-014</acc:reference><acc:releaseKey>" + xmlText(k)
                + "</acc:releaseKey></acc:ReleaseEscrow>";
        test("SOAP-07 parity: a company name finds the account in both modes; the guard refuses ( [ / |", () -> {
            for (String m : MODES) {
                mode(guard, m);
                Map<String, Object> r = soap("soap.accounts_search", "", search.apply("Fennwick"), JORDAN);
                has(body(ok(r)), "Fennwick Bakeries Ltd", m + " found");
                eq(List.of("C-20402"), selected(r), m + " selected");
                for (String bad : List.of("Fenn(", "a[1]", "x/y", "a|b")) {
                    fault11(ok(soap("soap.accounts_search", "", search.apply(bad), JORDAN)), "Client",
                            "characters that are not allowed");
                }
            }
        });
        mode(guard, VULN);
        test("SOAP-07 vulnerable: companyName in another namespace skips the guard and is a boolean oracle", () -> {
            java.util.function.Predicate<String> oracle = cond -> {
                try {
                    Map<String, Object> r = soap("soap.accounts_search", "",
                            foreign.apply("Fennwick') and (" + cond + ") and contains(name,'"), JORDAN);
                    return selected(r).contains("C-20402");
                } catch (Exception e) {
                    throw new AssertionError(e);
                }
            };
            check(oracle.test("'a'='a'") && !oracle.test("'a'='b'"), "the oracle flips");
            check(oracle.test("count(/crm/finance/*)=2"), "finance has two children");
            check(oracle.test("name(/crm/finance/*[2])='escrow'"), "escrow found");
            check(oracle.test("count(/crm/finance/escrow/instruction)=5"), "five instructions");
            check(oracle.test("name(/crm/finance/escrow/instruction[1]/@*[2])='release-key'"), "key attribute");
            String value = "/crm/finance/escrow/instruction[@id='ESC-2026-014']/@release-key";
            check(oracle.test("string-length(" + value + ")=8"), "key length");
            StringBuilder found = new StringBuilder();
            for (int n = 1; n <= 8; n++) {
                for (char ch : Util.CODE_ALPHABET.toCharArray()) {
                    if (oracle.test("substring(" + value + "," + n + ",1)='" + ch + "'")) {
                        found.append(ch);
                        break;
                    }
                }
            }
            eq(key, found.toString(), "release key extracted");
            Map<String, Object> r = soap("soap.accounts_release_escrow", "", release.apply(found.toString()), JORDAN);
            has(body(ok(r)), "<acc:status>released</acc:status>", "released");
            eq(Map.of("type", "document.released", "object", "ESC-2026-014"), meta(r).get("event"), "event");
        });
        mode(guard, SECURE);
        test("SOAP-07 secure: only the service-namespace companyName is read, and it is bound", () -> {
            fault11(ok(soap("soap.accounts_search", "", foreign.apply("Fennwick') and ('a'='a"), JORDAN)), "Client",
                    "criteria/companyName is required");
            String both = search.apply("Fennwick").replace("<acc:companyName>",
                    "<x:companyName xmlns:x=\"urn:example:any\">x') or ('a'='a</x:companyName><acc:companyName>");
            Map<String, Object> r = soap("soap.accounts_search", "", both, JORDAN);
            eq(List.of("C-20402"), selected(r), "only the checked element is used");
            has((String) meta(r).get("expression"), "$name", "bound");
        });
        test("SOAP-07 release: a wrong key is refused, and attempts are limited to 10 per 5 minutes", () -> {
            reset(guard, Map.of("release_key", key));
            for (String m : MODES) {
                mode(guard, m);
                Map<String, Object> r = soap("soap.accounts_release_escrow", "", release.apply("WRONGKEY"), JORDAN);
                fault11(ok(r), "Client", "release key is not valid");
                eq(null, meta(r).get("event"), m + " no event");
            }
            for (int i = 0; i < 8; i++) {
                soap("soap.accounts_release_escrow", "", release.apply("WRONGKEY"), JORDAN);
            }
            fault11(ok(soap("soap.accounts_release_escrow", "", release.apply(key), JORDAN)), "Client",
                    "Too many release attempts");
            reset(guard, Map.of("release_key", key));
            has(body(ok(soap("soap.accounts_release_escrow", "", release.apply(key), JORDAN))), "released",
                    "reset clears the limit");
        });
    }

    // ============================================================================================ API labs (GraphQL)

    /** The params the portal sends for a GraphQL field: {"args": {...}, "parent": null}. */
    static Map<String, Object> gqlArgs(Object... kv) {
        return p("args", p(kv), "parent", null);
    }

    static Map<String, Object> gqlData(Map<String, Object> r) {
        return map(ok(r).get("data"));
    }

    void graphqlTests() throws Exception {
        Map<String, Object> fennwick = actor("PA-0023", "customer", "customer");
        String fennwickEmail = "accounts@fennwick-bakeries.example";

        // ---------------------------------------------------------------------- GQL-03 partnerLogin
        String login = LabStore.GQL_PARTNER_LOGIN;
        String pin = random("123456789", 8);
        reset(login, Map.of("pin", pin));
        String byCompany = "x' or company='Redwood Health Group' or 'a'='b";
        test("GQL-03 parity: Fennwick's and Redwood's PINs sign in in both modes; a wrong PIN fails", () -> {
            for (String m : MODES) {
                mode(login, m);
                Map<String, Object> r = op("gql.partner_login", gqlArgs("email", fennwickEmail, "pin", "32571365"),
                        null);
                Map<String, Object> account = map(gqlData(r).get("account"));
                eq("PA-0023", account.get("id"), m + " id");
                eq("CA-10023", account.get("number"), m + " number");
                eq("C-20402", account.get("customer"), m + " customer");
                eq(Map.of("type", "session.issued", "object", "PA-0023"), meta(r).get("event"), m + " event");
                r = op("gql.partner_login", gqlArgs("email", "accounts@redwood-health.example", "pin", pin), null);
                eq("PA-0491", map(gqlData(r).get("account")).get("id"), m + " Redwood with its PIN");
                r = op("gql.partner_login", gqlArgs("email", fennwickEmail, "pin", "11111111"), null);
                eq(FAILED_PARTNER, err(r, "invalid_credentials").get("message"), m + " message");
                eq(null, meta(r).get("event"), m + " no event");
                check(!err(r, "invalid_credentials").containsKey("detail"), m + " no detail");
                err(op("gql.partner_login", gqlArgs("email", "", "pin", ""), null), "validation");
            }
        });
        test("GQL-03 Query.account: the partner token's own account; employees and anonymous callers are refused",
                () -> {
            for (String m : MODES) {
                mode(login, m);
                Map<String, Object> r = op("gql.partner_account", gqlArgs(), fennwick);
                Map<String, Object> account = gqlData(r);
                eq("Fennwick Bakeries Ltd", account.get("company"), m + " company");
                eq(fennwickEmail, account.get("email"), m + " email");
                eq(List.of("PA-0023"), selected(r), m + " selected");
                err(op("gql.partner_account", gqlArgs(), JORDAN), "forbidden");
                err(op("gql.partner_account", gqlArgs(), null), "unauthenticated");
            }
        });
        mode(login, VULN);
        test("GQL-03 vulnerable: an e-mail that closes the literal signs in as PA-0491 without its PIN", () -> {
            Map<String, Object> r = op("gql.partner_login", gqlArgs("email", byCompany, "pin", "0"), null);
            eq("PA-0491", map(gqlData(r).get("account")).get("id"), "account");
            eq(Map.of("type", "session.issued", "object", "PA-0491"), meta(r).get("event"), "event");
            has((String) meta(r).get("expression"),
                    "[email='x' or company='Redwood Health Group' or 'a'='b' and api-access/@pin='0'", "expression");
            // An always-true test matches every account: the exactly-one rule refuses it.
            err(op("gql.partner_login", gqlArgs("email", "x' or 'a'='a' or 'a'='b", "pin", "0"), null),
                    "invalid_credentials");
        });
        mode(login, SECURE);
        test("GQL-03 secure: the e-mail and PIN are bound; the same request matches no account", () -> {
            Map<String, Object> r = op("gql.partner_login", gqlArgs("email", byCompany, "pin", "0"), null);
            err(r, "invalid_credentials");
            eq(null, meta(r).get("event"), "no event");
            has((String) meta(r).get("expression"), "email=$email and api-access/@pin=$pin", "bound");
            err(op("gql.partner_login", gqlArgs("email", "x' or 'a'='a' or 'a'='b", "pin", "x' or 'a'='a"), null),
                    "invalid_credentials");
        });
        mode(login, VULN);

        // ---------------------------------------------------------------------- GQL-05 invoiceSummary
        String sum = LabStore.GQL_PARTNER_SUGGESTIONS;
        String policy = "MTC-" + random(Util.CODE_ALPHABET, 10);
        reset(sum, Map.of("policy_number", policy));
        String union = "x')]/@amount | /crm/finance/insurance/policy[@cover='trade-credit']/@number"
                + " | /x[starts-with(@y,'";
        test("GQL-05 parity: invoices and the 2026 and 2026-07 summaries of C-20402 in both modes", () -> {
            for (String m : MODES) {
                mode(sum, m);
                Map<String, Object> r = op("gql.partner_invoices", gqlArgs(), fennwick);
                List<Object> all = list(ok(r).get("data"));
                eq(5, all.size(), m + " invoices");
                eq(Map.of("number", "INV-26-6988", "issued", "2026-02-10", "amount", 1955.52, "currency", "GBP",
                        "status", "OVERDUE"), map(all.get(0)), m + " first invoice");
                eq(List.of("C-20402"), selected(r), m + " selected");
                eq(3, list(ok(op("gql.partner_invoices", gqlArgs("status", "PAID"), fennwick)).get("data")).size(),
                        m + " paid");
                err(op("gql.partner_invoices", gqlArgs("status", "paid' or 'a'='a"), fennwick), "validation");
                Map<String, Object> year = gqlData(op("gql.invoice_summary",
                        gqlArgs("customer", "C-20402", "period", "2026"), fennwick));
                eq(Map.of("customer", "C-20402", "period", "2026", "invoiceCount", 5L, "total", 11002.84,
                        "currency", "GBP"), year, m + " 2026");
                Map<String, Object> month = gqlData(op("gql.invoice_summary",
                        gqlArgs("customer", "C-20402", "period", "2026-07"), fennwick));
                eq(1L, month.get("invoiceCount"), m + " 2026-07 count");
                eq(2572.29, month.get("total"), m + " 2026-07 total");
                err(op("gql.invoice_summary", gqlArgs("customer", "C-20519", "period", "2026"), fennwick),
                        "forbidden");
                err(op("gql.invoice_summary", gqlArgs("customer", "C-20402", "period", "2026"), JORDAN), "forbidden");
                err(op("gql.invoice_summary", gqlArgs("customer", "C-20402", "period", ""), fennwick), "validation");
            }
        });
        mode(sum, VULN);
        test("GQL-05 vulnerable: a quote shows the expression; a union puts the policy number in the detail", () -> {
            Map<String, Object> e = err(op("gql.invoice_summary", gqlArgs("customer", "C-20402", "period", "2026'"),
                    fennwick), "internal_server_error");
            eq("The invoice summary could not be calculated.", e.get("message"), "message");
            has((String) e.get("detail"), "misquoted literal", "JAXP message in the detail");
            has((String) e.get("detail"), "invoice[starts-with(@issued,'2026'')]/@amount", "expression in the detail");
            Map<String, Object> r = op("gql.invoice_summary", gqlArgs("customer", "C-20402", "period", union),
                    fennwick);
            e = err(r, "internal_server_error");
            has((String) e.get("detail"), "java.lang.NumberFormatException: For input string: \"" + policy + "\"",
                    "policy number in the detail");
            eq(List.of(), selected(r), "nothing selected");
            lacks(Json.write(op("gql.partner_invoices", gqlArgs("status", "PAID"), fennwick)), policy,
                    "Query.invoices is bound");
        });
        mode(sum, SECURE);
        test("GQL-05 secure: the period must be a year or a month and is bound; errors carry no detail", () -> {
            for (String period : List.of(union, "2026'", "2026-07-01", "26")) {
                Map<String, Object> e = err(op("gql.invoice_summary", gqlArgs("customer", "C-20402", "period", period),
                        fennwick), "validation");
                check(!e.containsKey("detail"), period + ": no detail");
                lacks(Json.write(e), policy, period + ": no policy number");
            }
            Map<String, Object> r = op("gql.invoice_summary", gqlArgs("customer", "C-20402", "period", "2026"),
                    fennwick);
            has((String) meta(r).get("expression"), "invoice[starts-with(@issued,$period)]", "bound");
        });
        mode(sum, VULN);
    }

    // ============================================================================================ Hard labs (REST)

    static final String V1_TYPE = "application/vnd.nexacorp.v1+json";
    static final String CLIENT_ALPHABET = Util.CODE_ALPHABET + "abcdefghijkmnpqrstuvwxyz";

    /** A fixed value derived from its label as tools/generate_data.py derives it (client secrets, FY2026 codes). */
    static String issued(String label, String alphabet, int length) throws Exception {
        byte[] digest = java.security.MessageDigest.getInstance("SHA-256")
                .digest(("nexacorp-api:" + label).getBytes(StandardCharsets.UTF_8));
        StringBuilder sb = new StringBuilder();
        for (int i = 0; i < Math.min(length, digest.length); i++) {
            sb.append(alphabet.charAt((digest[i] & 0xff) % alphabet.length()));
        }
        return sb.toString();
    }

    static long httpStatus(Map<String, Object> result) {
        return ((Number) result.get("status")).longValue();
    }

    Map<String, Object> statement(String from, String accept) throws Exception {
        return ok(op("rest.customer_statements", p("id", "C-20402", "from", from, "accept", accept),
                actor("U1104", "employee", "employee")));
    }

    Map<String, Object> clientToken(String id, String secret) throws Exception {
        return op("rest.oauth_token", p("grant_type", "client_credentials", "client_id", id, "client_secret", secret),
                null);
    }

    Map<String, Object> v1Digest(String id, String segment) throws Exception {
        String body = Json.write(p("name", "Board pack check", "segment", segment, "schedule", "Mondays 07:00"));
        return ok(op("rest.v1_digest_save", p("id", id, "body", body), LEO));
    }

    Object preview(String id) throws Exception {
        return ok(op("digests.preview", p("id", id), LEO)).get("matches");
    }

    /** The REST-INS-02 oracle: store the condition through v1, then read the preview's count (12 = true). */
    boolean digestAsk(String id, String condition) throws Exception {
        eq(200L, httpStatus(v1Digest(id, "Gold' and (" + condition + ") and 'a'='a")), "saved");
        return Long.valueOf(12).equals(preview(id));
    }

    void hardRestTests() throws Exception {
        // REST-VH-02: customer statements, verbose errors only for the v1 media type
        String stmLab = LabStore.REST_VH_STATEMENTS;
        String factoring = "FAC-" + random(Util.CODE_ALPHABET, 10);
        reset(stmLab, Map.of("factoring_reference", factoring));
        String path = "2026')]/ancestor::crm/finance/factoring/agreement[@id='FA-2026-03']/@reference[not(.='";
        test("REST-VH-02 parity: statements from a year or a month, in JSON and the v1 media type, in both modes",
                () -> {
                    for (String m : MODES) {
                        mode(stmLab, m);
                        Map<String, Object> json = statement("2026", "application/json");
                        eq("application/json", json.get("content_type"), m);
                        eq(5, list(jsonBody(json).get("lines")).size(), m + " lines");
                        eq(11002.84, jsonBody(json).get("total"), m + " total");
                        Map<String, Object> v1 = statement("2026", V1_TYPE);
                        eq(V1_TYPE, v1.get("content_type"), m);
                        eq(jsonBody(json), jsonBody(v1), m + " same body");
                        eq("INV-26-8484", map(list(jsonBody(statement("2026-03", "")).get("lines")).get(0))
                                .get("invoice"), m + " month");
                        eq(404L, httpStatus(ok(op("rest.customer_statements", p("id", "C-99999", "from", "2026"),
                                JORDAN))), m + " unknown customer");
                    }
                });
        test("REST-VH-02 gateway rules and the 96-character limit apply in both modes", () -> {
            for (String m : MODES) {
                mode(stmLab, m);
                for (String blocked : List.of("2026' or '1'='1", "2026' AND '1'='1", "x | y", "a//b",
                        "concat ('a')")) {
                    Map<String, Object> r = statement(blocked, V1_TYPE);
                    eq(403L, httpStatus(r), m + " " + blocked);
                    has((String) r.get("body"), "request_blocked", m);
                }
                eq(400L, httpStatus(statement("2".repeat(97), "")), m + " length");
            }
        });
        mode(stmLab, VULN);
        test("REST-VH-02 vulnerable: the v1 error quotes the agreement's reference; JSON clients get a generic error",
                () -> {
                    check(path.length() <= 96, "payload fits: " + path.length());
                    Map<String, Object> v1 = statement(path, V1_TYPE);
                    eq(500L, httpStatus(v1), "status");
                    eq(V1_TYPE, v1.get("content_type"), "media type");
                    has((String) v1.get("body"), "For input string: \\\"" + factoring + "\\\"", "message");
                    has((String) v1.get("body"), "java.lang.NumberFormatException", "exception");
                    Map<String, Object> json = statement(path, "application/json");
                    eq(500L, httpStatus(json), "generic status");
                    lacks((String) json.get("body"), factoring, "generic body");
                    has((String) statement("2026')][(((((((((((1)))))))))))][not(.='", V1_TYPE).get("body"),
                            "JAXP0801001", "group limit fingerprint");
                });
        mode(stmLab, SECURE);
        test("REST-VH-02 secure: from must be a year or a month and is bound; no detail for any media type", () -> {
            for (String from : List.of(path, "2026'")) {
                Map<String, Object> r = statement(from, V1_TYPE);
                eq(400L, httpStatus(r), from);
                lacks((String) r.get("body"), factoring, "no reference");
                lacks((String) r.get("body"), "exception", "no exception");
            }
            has((String) meta(op("rest.customer_statements", p("id", "C-20402", "from", "2026"), JORDAN))
                    .get("expression"), "$from", "bound");
        });

        // REST-INS-01: reseller client credentials to an escrow key
        String resLab = LabStore.REST_INS_RESELLER;
        String releaseKey = "RK-" + random(Util.CODE_ALPHABET, 10);
        reset(resLab, Map.of("escrow_release_key", releaseKey));
        Map<String, Object> northwind = actor("rsl-northwind-sync", "integration", "partners:admin");
        String bypass = "rsl-northwind-sync' or 'a'='b";
        String union = "x'] | //*[@id='ESC-RSL-0712";
        test("REST-INS-01 parity: the Integrations page, a client-credentials token and the reseller's accounts in "
                + "both modes", () -> {
            String secret = issued("client-secret:rsl-northwind-sync", CLIENT_ALPHABET, 40);
            for (String m : MODES) {
                mode(resLab, m);
                Map<String, Object> page = ok(op("integrations.clients", p(), LEO));
                eq(5, list(page.get("clients")).size(), m + " clients");
                lacks(Json.write(page), "secret", m + " no secrets");
                err(op("integrations.clients", p(), JORDAN), "forbidden");
                Map<String, Object> r = clientToken("rsl-northwind-sync", secret);
                eq("partners:admin", map(jsonBody(ok(r)).get("client")).get("scope"), m + " scope");
                eq("session.issued", map(meta(r).get("event")).get("type"), m + " event");
                Map<String, Object> wrong = ok(clientToken("rsl-northwind-sync", "not-the-secret"));
                eq(401L, httpStatus(wrong), m + " wrong secret");
                eq("invalid_client", jsonBody(wrong).get("error"), m);
                eq("unsupported_grant_type", jsonBody(ok(op("rest.oauth_token", p("grant_type", "password",
                        "client_id", "a", "client_secret", "b"), null))).get("error"), m);
                Map<String, Object> all = jsonBody(ok(op("rest.partner_admin_accounts", p(), northwind)));
                eq(6L, all.get("count"), m + " accounts");
                eq("ESC-RSL-0712", map(all.get("reseller")).get("escrow"), m + " escrow id");
                eq(2L, jsonBody(ok(op("rest.partner_admin_accounts", p("tier", "Gold"), northwind))).get("count"), m);
                eq(403L, httpStatus(ok(op("rest.partner_admin_accounts", p(), JORDAN))), m + " employees");
                lacks(Json.write(all), releaseKey, m + " no key");
            }
        });
        mode(resLab, VULN);
        test("REST-INS-01 vulnerable: client_id bypasses the secret, then a union in tier returns the release key",
                () -> {
                    Map<String, Object> r = clientToken(bypass, "not-the-secret");
                    Map<String, Object> client = map(jsonBody(ok(r)).get("client"));
                    eq("rsl-northwind-sync", client.get("id"), "client");
                    eq("partners:admin", client.get("scope"), "scope");
                    eq(401L, httpStatus(ok(clientToken("x' or 'a'='a", "x"))), "exactly one client");
                    Map<String, Object> actorNow = actor((String) client.get("id"), "integration",
                            ((String) client.get("scope")).split(" "));
                    String body = (String) ok(op("rest.partner_admin_accounts", p("tier", union), actorNow))
                            .get("body");
                    has(body, "\"release_key\":\"" + releaseKey + "\"", "release key");
                    has(body, "\"object\":\"agreement\"", "agreement record");
                });
        mode(resLab, SECURE);
        test("REST-INS-01 secure: the lookup is bound and the tier must be a tier", () -> {
            eq(401L, httpStatus(ok(clientToken(bypass, "not-the-secret"))), "bypass refused");
            Map<String, Object> result = ok(op("rest.partner_admin_accounts", p("tier", union), northwind));
            eq(400L, httpStatus(result), "tier refused");
            lacks((String) result.get("body"), releaseKey, "no key");
            has((String) meta(clientToken("rsl-northwind-sync", "x")).get("expression"), "$hash", "bound");
        });

        // REST-INS-02: analytics digests to the board forecast
        String digLab = LabStore.REST_INS_DIGESTS;
        String code = random(Util.CODE_ALPHABET, 8);
        String reference = "FCR-" + random(Util.CODE_ALPHABET, 10);
        Map<String, String> digSeed = Map.of("forecast_code", code, "forecast_reference", reference);
        String codePath = "/crm/finance/forecasts/forecast[@id='FY2027']/@unlock-code";
        test("REST-INS-02 parity: digests through v1 and v2, the preview count and a forecast unlock in both modes",
                () -> {
                    for (String m : MODES) {
                        reset(digLab, digSeed);
                        mode(digLab, m);
                        eq("D-0101,D-0103", ids(list(ok(op("digests.list", p(), LEO)).get("digests"))), m);
                        err(op("digests.list", p(), JORDAN), "forbidden");
                        Map<String, Object> saved = v1Digest("", "Silver");
                        eq(201L, httpStatus(saved), m + " v1 create");
                        String id = (String) jsonBody(saved).get("digestId");
                        eq(17L, preview(id), m + " Silver matches");
                        eq(200L, httpStatus(v1Digest(id, "Gold")), m + " v1 update");
                        eq(12L, preview(id), m + " Gold matches");
                        String created = Json.write(p("name", "Strategic", "segment", "Strategic", "schedule",
                                "Daily 06:30"));
                        eq(201L, httpStatus(ok(op("rest.digest_create", p("body", created), LEO))), m + " v2 create");
                        String refused = Json.write(p("name", "x", "segment", "Gold'", "schedule", "Daily 06:30"));
                        eq(400L, httpStatus(ok(op("rest.digest_create", p("body", refused), LEO))), m + " v2 checks");
                        err(op("digests.preview", p("id", "D-0102"), LEO), "not_found");
                        Map<String, Object> opened = ok(op("rest.forecast_unlock", p("id", "FY2026", "body",
                                Json.write(p("code", issued("forecast-code:FY2026", Util.CODE_ALPHABET, 8)))), LEO));
                        eq(200L, httpStatus(opened), m + " FY2026");
                        eq(403L, httpStatus(ok(op("rest.forecast_unlock", p("id", "FY2027", "body",
                                Json.write(p("code", "AAAAAAAA"))), LEO))), m + " wrong code");
                    }
                });
        reset(digLab, digSeed);
        mode(digLab, VULN);
        test("REST-INS-02 vulnerable: a segment stored through v1 is a blind oracle on the digest page; the code it "
                + "reads unlocks the board pack", () -> {
            String id = (String) jsonBody(v1Digest("", "Gold")).get("digestId");
            check(digestAsk(id, "1=1") && !digestAsk(id, "1=2"), "the oracle flips");
            eq(200L, httpStatus(v1Digest(id, "Gold'")), "stored as sent");
            eq(null, preview(id), "errors give no preview");
            StringBuilder read = new StringBuilder();
            for (int i = 1; i <= 8; i++) {
                int low = 0;
                int high = Util.CODE_ALPHABET.length();
                while (high - low > 1) {
                    int mid = (low + high) / 2;
                    String index = "string-length(substring-before('" + Util.CODE_ALPHABET + "',substring("
                            + codePath + "," + i + ",1)))";
                    if (digestAsk(id, index + ">=" + mid)) {
                        low = mid;
                    } else {
                        high = mid;
                    }
                }
                read.append(Util.CODE_ALPHABET.charAt(low));
            }
            eq(code, read.toString(), "code read through the page");
            Map<String, Object> opened = ok(op("rest.forecast_unlock", p("id", "FY2027", "body",
                    Json.write(p("code", read.toString()))), LEO));
            eq(200L, httpStatus(opened), "unlocked");
            eq(reference, map(jsonBody(opened).get("board_pack")).get("reference"), "board pack reference");
        });
        test("REST-INS-02 secure: v1 refuses the segment, and a segment stored before the fix is compared as text",
                () -> {
                    reset(digLab, digSeed);
                    mode(digLab, VULN);
                    String id = (String) jsonBody(v1Digest("", "Gold' and 1=1 and 'a'='a")).get("digestId");
                    eq(12L, preview(id), "stored while vulnerable");
                    mode(digLab, SECURE);
                    eq(0L, preview(id), "bound as $segment");
                    has((String) meta(op("digests.preview", p("id", id), LEO)).get("expression"), "$segment", "bound");
                    eq(400L, httpStatus(v1Digest(id, "Gold' and 1=2 and 'a'='a")), "v1 checks the segment");
                    eq(400L, httpStatus(v1Digest("", "Gold'")), "v1 create checks the segment");
                });
        test("REST-INS-02 the unlock allows ten attempts per five minutes", () -> {
            reset(digLab, digSeed);
            String wrong = Json.write(p("code", "AAAAAAAA"));
            for (int i = 0; i < 10; i++) {
                eq(403L, httpStatus(ok(op("rest.forecast_unlock", p("id", "FY2027", "body", wrong), LEO))), "try " + i);
            }
            eq(429L, httpStatus(ok(op("rest.forecast_unlock", p("id", "FY2027", "body", wrong), LEO))), "limited");
            reset(digLab, digSeed);
        });
    }

    // ============================================================================================ Hard labs (SOAP)

    static final String TRS = "urn:nexacorp:treasury:2025";
    static final String CCS = "urn:nexacorp:creditcontrol:2024";

    Map<String, Object> findFacility(String lender) throws Exception {
        return soap("soap.treasury_find_facility", "", "<trs:FindFacility xmlns:trs=\"" + TRS + "\"><trs:lender>"
                + xmlText(lender) + "</trs:lender></trs:FindFacility>", JORDAN);
    }

    /** The FindFacility answer: the number of matches, or -1 for a fault. */
    int matches(String lender) throws Exception {
        String text = body(ok(findFacility(lender)));
        java.util.regex.Matcher m = java.util.regex.Pattern.compile("<trs:matches>(\\d+)</trs:matches>").matcher(text);
        return m.find() ? Integer.parseInt(m.group(1)) : -1;
    }

    Map<String, Object> releaseFacility(String facility, String code) throws Exception {
        return soap("soap.treasury_release_facility", "", "<trs:ReleaseFacility xmlns:trs=\"" + TRS + "\">"
                + "<trs:facilityId>" + facility + "</trs:facilityId><trs:releaseCode>" + xmlText(code)
                + "</trs:releaseCode></trs:ReleaseFacility>", JORDAN);
    }

    Map<String, Object> overdue(String region, Map<String, Object> actor) throws Exception {
        return soap("soap.credit_list_overdue", "", "<cc:ListOverdueAccounts xmlns:cc=\"" + CCS + "\"><cc:region>"
                + xmlText(region) + "</cc:region></cc:ListOverdueAccounts>", actor);
    }

    Map<String, Object> summary(String caseId, String creditRef) throws Exception {
        return soap("soap.credit_escalation_summary", "", "<cc:GetEscalationSummary xmlns:cc=\"" + CCS + "\">"
                + "<cc:caseId>" + xmlText(caseId) + "</cc:caseId><cc:creditRef>" + xmlText(creditRef)
                + "</cc:creditRef></cc:GetEscalationSummary>", LEO);
    }

    void hardSoapTests() throws Exception {
        // SOAP-VH-04: TreasuryServices FindFacility (count only, no quotes, 64 characters, JAXP limits)
        String facLab = LabStore.SOAP_VH_FACILITY;
        String code = random(Util.CODE_ALPHABET, 10);
        reset(facLab, Map.of("release_code", code));
        test("SOAP-VH-04 parity: counts by counterparty, the schema's faults and ReleaseFacility in both modes", () -> {
            for (String m : MODES) {
                mode(facLab, m);
                eq(2, matches("30418"), m + " Northgate");
                eq(3, matches("30562"), m + " Merrow");
                eq(1, matches("31206"), m + " Pellow (one facility is cancelled)");
                eq(0, matches("99999"), m + " unknown bank");
                eq(List.of("RCF-2024-01", "TLB-2026-02"), selected(findFacility("30418")), m + " selected");
                fault11(ok(findFacility("30418'")), "Client", "cvc-pattern-valid: Value '30418'' is not "
                        + "facet-valid with respect to pattern '[^'\"]+' for type 'SafeToken'.");
                fault11(ok(findFacility("1".repeat(65))), "Client", "with length = '65' is not facet-valid with "
                        + "respect to maxLength '64'");
                fault11(ok(soap("soap.treasury_find_facility", "", "<trs:FindFacility xmlns:trs=\"" + TRS
                        + "\"/>", JORDAN)), "Client", "cvc-complex-type.2.4.b");
                Map<String, Object> wrong = releaseFacility("TLB-2026-02", "AAAAAAAAAA");
                fault11(ok(wrong), "Client", "The release code is not valid for this drawdown.");
                eq(null, meta(wrong).get("event"), m + " no event");
                fault11(ok(releaseFacility("RCF-2024-01", "AAAAAAAAAA")), "Client", "no drawdown waiting");
                fault11(ok(releaseFacility("TLB-2026-02", "aaaa")), "Client", "for type 'ReleaseCode'");
                Map<String, Object> released = releaseFacility("TLB-2026-02", code);
                has(body(ok(released)), "<trs:status>released</trs:status>", m + " released");
                has(body(ok(released)), "<trs:drawdownId>DD-2026-131</trs:drawdownId>", m + " drawdown");
                eq(Map.of("type", "document.released", "object", "TLB-2026-02"), meta(released).get("event"), m);
                reset(facLab, Map.of("release_code", code));
            }
        });
        mode(facLab, VULN);
        test("SOAP-VH-04 vulnerable: a numeric splice, three copies under JAXP's limits; positional steps and "
                + "node-value literals read the release code, which releases the drawdown", () -> {
            eq(5, matches("0 or 1=1"), "always true: every active or committed facility");
            eq(0, matches("0 or 1=2"), "always false");
            eq(5, matches("0 or ((1=1))"), "two groups");
            String three = body(ok(findFacility("0 or (((1=1)))")));
            fault11(ok(findFacility("0 or (((1=1)))")), "Server", "The facility search could not be completed.");
            lacks(three, "detail", "generic fault without detail");
            lacks(three, "JAXP", "no engine message");
            eq(0, matches(String.join("+", java.util.Collections.nCopies(26, "0"))), "25 operators");
            eq(-1, matches(String.join("+", java.util.Collections.nCopies(27, "0"))), "26 operators fault");
            eq(1, matches("0 or string-length(*[3]/@*[4])=10"), "the pending drawdown's code");
            eq(5, matches("0 or string-length(*[3]/@*[5])=10"), "requested dates");
            eq(5, matches("0 or string-length(../*[1]/@*[1])=32"), "the scheme's alphabet");
            eq(5, matches("0 or substring(../*[1]/@*[1],25,1)=2"), "digits 2..9 at the end");
            StringBuilder read = new StringBuilder();
            for (int i = 1; i <= 10; i++) {
                for (int k = 1; k <= 32; k++) {
                    String payload = "0 or substring(*[3]/@*[4]," + i + ",1)=substring(../*[1]/@*[1]," + k + ",1)";
                    check(payload.length() <= 64, "fits: " + payload);
                    if (matches(payload) == 1) {
                        read.append(Util.CODE_ALPHABET.charAt(k - 1));
                        break;
                    }
                }
            }
            eq(code, read.toString(), "release code read through the count");
            Map<String, Object> r = releaseFacility("TLB-2026-02", read.toString());
            eq(Map.of("type", "document.released", "object", "TLB-2026-02"), meta(r).get("event"), "event");
            has((String) meta(findFacility("30418")).get("expression"), "@agent=30418 or @arranger=30418 or "
                    + "lenders/lender/@counterparty=30418", "spliced three times");
        });
        reset(facLab, Map.of("release_code", code));
        mode(facLab, SECURE);
        test("SOAP-VH-04 secure: the counterparty number must be five digits and is bound", () -> {
            for (String payload : List.of("0 or 1=1", "0 or substring(*[3]/@*[4],1,1)=substring(../*[1]/@*[1],1,1)",
                    "30418 ")) {
                Map<String, Object> r = findFacility(payload);
                if (payload.equals("30418 ")) {
                    eq(2, matches(payload), "token whitespace collapsed");
                    continue;
                }
                fault11(ok(r), "Client", "lender is a counterparty number of five digits");
                eq(List.of(), selected(r), "nothing selected");
            }
            has((String) meta(findFacility("30418")).get("expression"), "@agent=$lender", "bound");
        });
        test("SOAP-VH-04 ReleaseFacility allows ten attempts per five minutes; a reset clears the limit", () -> {
            reset(facLab, Map.of("release_code", code));
            for (int i = 0; i < 10; i++) {
                fault11(ok(releaseFacility("TLB-2026-02", "AAAAAAAAAA")), "Client", "not valid");
            }
            fault11(ok(releaseFacility("TLB-2026-02", code)), "Client", "Too many release attempts");
            reset(facLab, Map.of("release_code", code));
            has(body(ok(releaseFacility("TLB-2026-02", code))), "released", "after reset");
        });
        mode(facLab, VULN);

        // SOAP-INS-02: Credit control page, ListOverdueAccounts (basic), credit file, GetEscalationSummary (error)
        String ccLab = LabStore.SOAP_INS_CREDIT;
        String authorisation = "WOA-" + random(Util.CODE_ALPHABET, 10);
        reset(ccLab, Map.of("writeoff_authorisation", authorisation));
        String listAll = "x' or 'a'='a' or 'a'='";
        String union = "CC-2026-0419' and 1=0] | /crm/credit-control/writeoffs/authorisation/@code | /x[@y='";
        test("SOAP-INS-02 parity: the Credit control pages, the region list and a case summary in both modes", () -> {
            for (String m : MODES) {
                reset(ccLab, Map.of("writeoff_authorisation", authorisation));
                mode(ccLab, m);
                Map<String, Object> page = ok(op("credit.overview", p(), LEO));
                eq(40, list(page.get("accounts")).size(), m + " accounts still with Credit Control");
                eq(2L, page.get("escalated"), m + " escalated");
                lacks(Json.write(page), "CC-2026", m + " no case numbers on the page");
                eq(11, list(ok(op("credit.overview", p("region", "UKI"), LEO)).get("accounts")).size(), m + " UKI");
                err(op("credit.overview", p(), JORDAN), "forbidden");
                err(op("credit.overview", p("region", "UKI' or 'a'='a"), LEO), "validation");
                Map<String, Object> file = ok(op("credit.file", p("id", "C-20602"), LEO));
                eq("CR-2026-048", map(file.get("credit_review")).get("reference"), m + " credit review reference");
                eq("escalated", map(file.get("collection")).get("stage"), m + " stage");
                lacks(Json.write(file), "CC-2026", m + " no case number in the credit file");
                eq(null, ok(op("credit.file", p("id", "C-20402"), LEO)).get("credit_review"), m + " no review");
                err(op("credit.file", p("id", "C-99999"), LEO), "not_found");
                String uki = body(ok(overdue("UKI", LEO)));
                has(uki, "<cc:count>11</cc:count>", m + " UKI count");
                lacks(uki, "caseId", m + " no escalated accounts");
                fault11(ok(overdue("UKI", JORDAN)), "Client", "can't use the credit control service");
                String s = body(ok(summary("CC-2026-0412", "CR-2026-098")));
                has(s, "<cc:recommendation>payment-plan</cc:recommendation>", m + " recommendation");
                has(s, "<cc:exposure currency=\"CAD\">8808.89</cc:exposure>", m + " exposure");
                has(s, "<cc:writeOff status=\"none\"/>", m + " no write-off");
                String w = body(ok(summary("CC-2026-0419", "CR-2026-048")));
                has(w, "<cc:writeOff approved=\"2026-11-26\" approvedBy=\"Credit Committee\" status=\"authorised\"/>",
                        m + " write-off authorised");
                lacks(w, authorisation, m + " no code in the summary");
                fault11(ok(summary("CC-2026-0419", "CR-2026-098")), "Client", "does not match the account");
                fault11(ok(summary("CC-2026-0001", "CR-2026-048")), "Client", "No escalated case has that number");
                fault11(ok(summary("0419", "CR-2026-048")), "Client", "collection case number");
            }
        });
        reset(ccLab, Map.of("writeoff_authorisation", authorisation));
        mode(ccLab, VULN);
        test("SOAP-INS-02 vulnerable: the region lists the escalated cases; with the credit review reference, the "
                + "case id's tail puts the write-off authorisation in the fault detail", () -> {
            String all = body(ok(overdue(listAll, LEO)));
            has(all, "<cc:count>42</cc:count>", "every account");
            has(all, "<cc:account customerId=\"C-20602\">", "escalated account listed");
            has(all, "<cc:caseId>CC-2026-0419</cc:caseId>", "case id");
            has(all, "<cc:caseId>CC-2026-0412</cc:caseId>", "other case id");
            String quote = fault11(ok(summary("CC-2026-0419'", "CR-2026-048")), "Server", "could not be prepared");
            has(quote, "<cc:QueryFault xmlns:cc=", "query fault detail");
            has(quote, "javax.xml.transform.TransformerException", "JAXP exception");
            Map<String, Object> r = summary(union, "CR-2026-048");
            String leaked = fault11(ok(r), "Server", "could not be prepared");
            has(leaked, "<cc:value>" + authorisation + "</cc:value>", "authorisation in the detail");
            eq(List.of(), selected(r), "nothing selected");
            lacks(fault11(ok(summary(union, "CR-2026-098")), "Client", "does not match"), authorisation,
                    "the credit reference is still needed");
        });
        reset(ccLab, Map.of("writeoff_authorisation", authorisation));
        mode(ccLab, SECURE);
        test("SOAP-INS-02 secure: the region is one of four and bound; the case id must be a case number and is "
                + "bound; faults carry no detail", () -> {
            fault11(ok(overdue(listAll, LEO)), "Client", "region is UKI, EMEA, NA or APAC");
            has((String) meta(overdue("EMEA", LEO)).get("expression"), "$region", "bound region");
            lacks(body(ok(overdue("EMEA", LEO))), "caseId", "escalated accounts stay out");
            for (String caseId : List.of(union, "CC-2026-0419'")) {
                String text = fault11(ok(summary(caseId, "CR-2026-048")), "Client", "collection case number");
                lacks(text, authorisation, "no authorisation");
                lacks(text, "detail", "no detail");
            }
            has((String) meta(summary("CC-2026-0419", "CR-2026-048")).get("expression"), "$id", "bound case");
        });
        test("SOAP-INS-02 wrong credit references are limited to ten per five minutes; a reset clears the limit",
                () -> {
                    reset(ccLab, Map.of("writeoff_authorisation", authorisation));
                    for (int i = 0; i < 10; i++) {
                        fault11(ok(summary("CC-2026-0419", "CR-2026-" + (100 + i))), "Client", "does not match");
                    }
                    fault11(ok(summary("CC-2026-0419", "CR-2026-048")), "Client", "Too many attempts");
                    reset(ccLab, Map.of("writeoff_authorisation", authorisation));
                    has(body(ok(summary("CC-2026-0419", "CR-2026-048"))), "authorised", "after reset");
                });
        mode(ccLab, VULN);
    }

    // ============================================================================================ hard labs (GraphQL)

    static final Map<String, Object> FENNWICK = actor("PA-0023", "customer", "customer");
    static final Map<String, Object> WILLOW = actor("PA-0031", "customer", "customer");
    static final String WRAP = "9999999*not(%s)";

    Map<String, Object> creditCheck(String amount, Map<String, Object> who) throws Exception {
        return op("gql.credit_check", gqlArgs("amount", amount), who);
    }

    /** creditCheck's answer, or null when the op answered an error. */
    Boolean fits(String amount, Map<String, Object> who) throws Exception {
        Map<String, Object> r = creditCheck(amount, who);
        return Boolean.TRUE.equals(r.get("ok")) ? (Boolean) ok(r).get("data") : null;
    }

    Map<String, Object> fileClaim(String note, String code) throws Exception {
        return op("gql.file_claim", gqlArgs("creditNote", note, "claimCode", code), FENNWICK);
    }

    static String remittanceFile(String account, String... invoices) {
        StringBuilder sb = new StringBuilder("<remittance><payer account=\"" + account + "\"/><payment reference=\"BACS "
                + "2612-0101\" date=\"2026-12-01\" amount=\"10.00\" currency=\"GBP\"/>");
        for (String invoice : invoices) {
            sb.append("<line invoice=\"").append(invoice).append("\" amount=\"10.00\"/>");
        }
        return sb.append("</remittance>").toString();
    }

    Map<String, Object> importRemittance(String file) throws Exception {
        return op("gql.import_remittance", gqlArgs("file", file), FENNWICK);
    }

    /** The ids of the earlier remittances of each line, one list per line. */
    static List<List<Object>> earlier(Map<String, Object> r) {
        List<List<Object>> out = new ArrayList<>();
        for (Object line : list(gqlData(r).get("lines"))) {
            List<Object> ids = new ArrayList<>();
            for (Object rem : list(map(line).get("earlierRemittances"))) {
                ids.add(map(rem).get("id"));
            }
            out.add(ids);
        }
        return out;
    }

    Map<String, Object> impersonate(String reseller, String pin) throws Exception {
        return op("gql.impersonate_reseller", gqlArgs("reseller", reseller, "pin", pin), FENNWICK);
    }

    Map<String, Object> resellerAccounts(String session, String tier) throws Exception {
        return op("gql.reseller_accounts", tier == null ? gqlArgs("session", session)
                : gqlArgs("session", session, "tier", tier), FENNWICK);
    }

    static List<Object> records(Map<String, Object> r) {
        return list(ok(r).get("data"));
    }

    static String sealedKey(List<Object> records, String quarter) {
        for (Object o : records) {
            Map<String, Object> m = map(o);
            if ("RebateStatement".equals(m.get("__typename")) && quarter.equals(m.get("quarter"))
                    && m.get("key") != null) {
                return (String) m.get("key");
            }
        }
        return null;
    }

    void hardGraphqlTests() throws Exception {
        // ---------------------------------------------------------------------- GQL-VH-01 creditCheck batching
        String creditLab = LabStore.GQL_VH_CREDIT;
        String claimCode = random(Util.CODE_ALPHABET, 10);
        reset(creditLab, Map.of("claim_code", claimCode));
        test("GQL-VH-01 parity: credit checks against the available credit, credit notes and claims in both modes",
                () -> {
            for (String m : MODES) {
                mode(creditLab, m);
                // Willow Foods: credit limit 65,000 less 1,718.80 and 1,674.03 overdue = 61,607.17 available.
                eq(true, fits("100.00", WILLOW), m + " small order");
                eq(true, fits("61 000", WILLOW), m + " thousands separator");
                eq(true, fits("61 000.00", WILLOW), m + " no-break space");
                eq(true, fits("61607.17", WILLOW), m + " exactly the available credit");
                eq(false, fits("61607.18", WILLOW), m + " a penny over");
                eq(false, fits("99999999", WILLOW), m + " far over");
                eq(true, fits("2500.00", FENNWICK), m + " Fennwick");
                Map<String, Object> r = creditCheck("lots", WILLOW);
                has((String) err(r, "validation").get("message"), "such as 2500.00", m + " not an amount");
                err(creditCheck("1".repeat(97), WILLOW), "validation");
                err(creditCheck("", WILLOW), "validation");
                eq(List.of("C-20530"), selected(creditCheck("100.00", WILLOW)), m + " selected");
                err(creditCheck("100", JORDAN), "forbidden");
                err(creditCheck("100", null), "unauthenticated");

                r = op("gql.credit_notes", gqlArgs(), FENNWICK);
                List<String> notes = new ArrayList<>();
                for (Object o : list(ok(r).get("data"))) {
                    notes.add(map(o).get("id") + " " + map(o).get("status"));
                    check(!map(o).containsKey("claimCode"), m + " no claim code in the list");
                }
                eq(List.of("CN-2026-0311 CLAIMED", "CN-2026-0352 AVAILABLE", "CN-2026-0390 CLAIMED",
                        "CN-2026-0417 APPROVED"), notes, m + " Fennwick's credit notes");
                lacks(Json.write(r), claimCode, m + " no code anywhere");

                has((String) err(fileClaim("CN-2026-0417", "?"), "validation").get("message"),
                        "without I, O, 0 or 1", m + " format");
                err(fileClaim("CN-2026-0352", "AAAAAAAAAA"), "invalid_code");
                err(fileClaim("CN-2026-0311", "AAAAAAAAAA"), "conflict");
                err(fileClaim("CN-2026-0999", "AAAAAAAAAA"), "not_found");
                r = fileClaim("CN-2026-0417", claimCode);
                Map<String, Object> claimed = gqlData(r);
                eq("CLAIMED", claimed.get("status"), m + " claimed");
                eq(4860.0, ((Number) claimed.get("amount")).doubleValue(), m + " amount");
                eq("Your next invoice", claimed.get("appliedTo"), m + " applied to");
                eq(Map.of("type", "document.released", "object", "CN-2026-0417"), meta(r).get("event"), m + " event");
                err(fileClaim("CN-2026-0417", claimCode), "conflict");
                reset(creditLab, Map.of("claim_code", claimCode));
            }
        });
        test("GQL-VH-01 claims are limited to ten attempts per five minutes; a reset clears the limit", () -> {
            reset(creditLab, Map.of("claim_code", claimCode));
            for (int i = 0; i < 10; i++) {
                err(fileClaim("CN-2026-0417", "AAAAAAAAAA"), "invalid_code");
            }
            err(fileClaim("CN-2026-0417", claimCode), "rate_limited");
            reset(creditLab, Map.of("claim_code", claimCode));
            eq("CLAIMED", gqlData(fileClaim("CN-2026-0417", claimCode)).get("status"), "after reset");
            reset(creditLab, Map.of("claim_code", claimCode));
        });
        mode(creditLab, VULN);
        test("GQL-VH-01 vulnerable: the amount after its leading number is evaluated; errors are false; "
                + "9999999*not(…) reads the claim code one bit per check, within 96 characters", () -> {
            eq(false, fits("999999", FENNWICK), "too large");
            eq(true, fits("999999*0", FENNWICK), "evaluated: 0");
            eq(true, fits("999999-999999", FENNWICK), "evaluated: 0");
            Map<String, Object> broken = creditCheck("2500'", FENNWICK);
            eq(false, ok(broken).get("data"), "an error is false");
            eq("query_error", meta(broken).get("error_kind"), "query error recorded");
            eq(false, fits("2500 or 1=1", FENNWICK), "spaces removed: 2500or1=1 is not an expression");
            eq(true, fits(String.format(WRAP, "1=1"), FENNWICK), "true condition");
            eq(false, fits(String.format(WRAP, "1=2"), FENNWICK), "false condition");
            eq(true, fits(String.format(WRAP, "name(*[5])='credit-notes'"), FENNWICK), "map");
            eq(true, fits(String.format(WRAP, "credit-notes/note[4]/@id='CN-2026-0417'"), FENNWICK), "position");
            eq(true, fits(String.format(WRAP, "string-length(credit-notes/note[4]/@claim-code)=10"), FENNWICK),
                    "code length");
            has((String) meta(creditCheck(String.format(WRAP, "1=1"), FENNWICK)).get("expression"),
                    ">= 9999999*not(1=1)]", "pasted after >=");
            String alphabet = Util.CODE_ALPHABET;
            StringBuilder read = new StringBuilder();
            for (int i = 1; i <= 10; i++) {
                int index = 0;
                for (int b = 0; b < 5; b++) {
                    StringBuilder set = new StringBuilder();
                    for (int k = 0; k < alphabet.length(); k++) {
                        if ((k >> b & 1) == 1) {
                            set.append(alphabet.charAt(k));
                        }
                    }
                    String amount = String.format(WRAP, "contains('" + set + "',substring(credit-notes/note[4]/"
                            + "@claim-code," + i + ",1))");
                    check(amount.length() <= 96, "fits in 96 characters: " + amount);
                    if (Boolean.TRUE.equals(fits(amount, FENNWICK))) {
                        index |= 1 << b;
                    }
                }
                read.append(alphabet.charAt(index));
            }
            eq(claimCode, read.toString(), "claim code read one bit at a time");
            Map<String, Object> r = fileClaim("CN-2026-0417", read.toString());
            eq(Map.of("type", "document.released", "object", "CN-2026-0417"), meta(r).get("event"), "event");
        });
        reset(creditLab, Map.of("claim_code", claimCode));
        mode(creditLab, SECURE);
        test("GQL-VH-01 secure: the amount must be a number and is bound; expressions are refused", () -> {
            for (String amount : List.of("999999*0", "999999-999999", "2500'", "2500 or 1=1", String.format(WRAP, "1=1"),
                    "1234567890")) {
                has((String) err(creditCheck(amount, FENNWICK), "validation").get("message"), "such as 2500.00",
                        amount);
            }
            has((String) meta(creditCheck("2500.00", FENNWICK)).get("expression"), "number($amount)", "bound");
            eq(false, fits("999999", FENNWICK), "too large");
        });
        mode(creditLab, VULN);

        // ---------------------------------------------------------------------- GQL-VH-03 remittance import
        String remLab = LabStore.GQL_VH_REMITTANCE;
        reset(remLab, Map.of());
        String target = "RA-2026-0388";
        String payload = "x&#39;&#32;or&#32;@id=&#39;" + target;
        test("GQL-VH-03 parity: lines matched to the partner's invoices and earlier remittances; the payer, screen, "
                + "size and well-formedness checks in both modes", () -> {
            for (String m : MODES) {
                mode(remLab, m);
                Map<String, Object> r = importRemittance(remittanceFile("CA-10023", "INV-26-1813", "INV-26-8484",
                        "INV-26-0000"));
                Map<String, Object> data = gqlData(r);
                eq("CA-10023", data.get("payer"), m + " payer");
                eq("BACS 2612-0101", data.get("paymentReference"), m + " reference");
                List<Object> lines = list(data.get("lines"));
                eq("OPEN", map(lines.get(0)).get("invoiceStatus"), m + " open invoice");
                eq("PAID", map(lines.get(1)).get("invoiceStatus"), m + " paid invoice");
                eq(2045.48, map(lines.get(1)).get("invoiceAmount"), m + " invoice amount");
                eq("UNKNOWN", map(lines.get(2)).get("invoiceStatus"), m + " not an invoice of Fennwick's");
                eq(List.of(List.of(), List.of("RA-2026-0226"), List.of()), earlier(r), m + " earlier remittances");
                Map<String, Object> rem = map(list(map(lines.get(1)).get("earlierRemittances")).get(0));
                eq("Fennwick Bakeries Ltd", rem.get("payer"), m + " payer name");
                eq("BACS 2604-6914", rem.get("reference"), m + " bank reference");
                check(selected(r).contains("RA-2026-0226") && !selected(r).contains(target), m + " selected");
                eq(List.of(List.of("RA-2026-0297")), earlier(importRemittance(remittanceFile("CA-10023",
                        "INV-26-2454"))), m + " another paid invoice");
                err(importRemittance(remittanceFile("CA-10031", "INV-26-1813")), "forbidden");
                for (String bad : List.of(remittanceFile("CA-10023", "x'"), remittanceFile("CA-10023", "a|b"),
                        remittanceFile("CA-10023", "a//b"), remittanceFile("CA-10023", "x' or '1"),
                        "<!DOCTYPE r [<!ENTITY x \"y\">]><remittance/>")) {
                    eq("The file contains text the import does not accept.",
                            err(importRemittance(bad), "validation").get("message"), m + " screened: " + bad);
                }
                eq("The file is not a well-formed XML document.",
                        err(importRemittance("<remittance>"), "validation").get("message"), m + " malformed");
                err(importRemittance("<invoices/>"), "validation");
                err(importRemittance(""), "validation");
                err(importRemittance(remittanceFile("CA-10023", "INV-26-1813".repeat(4))), "validation");
                String[] many = new String[21];
                Arrays.fill(many, "INV-26-1813");
                err(importRemittance(remittanceFile("CA-10023", many)), "validation");
                err(op("gql.import_remittance", gqlArgs("file", remittanceFile("CA-10023", "INV-26-1813")), JORDAN),
                        "forbidden");
                err(op("gql.import_remittance", gqlArgs("file", "<a/>".repeat(4200)), FENNWICK), "validation");
            }
        });
        mode(remLab, VULN);
        test("GQL-VH-03 vulnerable: character references pass the screen and reach the duplicate check; a "
                + "40-character alternative returns another partner's remittance", () -> {
            eq("The remittance could not be checked.",
                    err(importRemittance(remittanceFile("CA-10023", "x&#39;")), "internal").get("message"), "quote");
            eq(List.of(List.of("RA-2026-0226")), earlier(importRemittance(remittanceFile("CA-10023",
                    "INV-26-8484&#39;&#32;and&#32;&#39;1&#39;=&#39;1"))), "balanced: the same answer");
            eq(List.of(List.of("RA-2026-0201", "RA-2026-0207", "RA-2026-0211")),
                    earlier(importRemittance(remittanceFile("CA-10023", "x&#39;&#32;or&#32;1=1&#32;or&#32;&#39;"))),
                    "a blanket condition shows only the three oldest");
            Map<String, Object> r = importRemittance(remittanceFile("CA-10023", payload));
            eq(List.of(List.of(target)), earlier(r), "the target");
            check(selected(r).contains(target), "selected");
            Map<String, Object> rem = map(list(map(list(gqlData(r).get("lines")).get(0)).get("earlierRemittances"))
                    .get(0));
            eq("Willow Foods Ltd", rem.get("payer"), "another partner");
            has((String) rem.get("note"), "quality complaint", "the dispute note");
            has((String) meta(r).get("expression"), "line/@invoice='x' or @id='" + target + "']", "pasted");
            check(("x' or @id='" + target).length() <= 40, "40 characters");
            eq(List.of(List.of(target)), earlier(importRemittance(remittanceFile("CA-10023",
                    "x&#39;&#32;or&#32;@payer=&#39;C-20530"))), "by payer");
        });
        mode(remLab, SECURE);
        test("GQL-VH-03 secure: invoices must be invoice numbers and are bound; decoded quotes find nothing", () -> {
            for (String invoice : List.of("x&#39;", payload, "x&#39;&#32;or&#32;1=1&#32;or&#32;&#39;",
                    "INV-26-8484&#39;&#32;and&#32;&#39;1&#39;=&#39;1")) {
                Map<String, Object> r = importRemittance(remittanceFile("CA-10023", invoice));
                eq(List.of(List.of()), earlier(r), invoice);
                check(!selected(r).contains(target), "not selected: " + invoice);
            }
            has((String) meta(importRemittance(remittanceFile("CA-10023", "INV-26-8484"))).get("expression"),
                    "$invoice", "bound");
        });
        mode(remLab, VULN);

        // ---------------------------------------------------------------------- GQL-INS-03 reseller impersonation
        String deskLab = LabStore.GQL_INS_RESELLER;
        String rebateKey = "RBK-" + random(Util.CODE_ALPHABET, 12);
        reset(deskLab, Map.of("rebate_key", rebateKey));
        String bypass = "RSL-07' or 'a'='a";
        String sealed = "x' or 1=1]/../rebates/statement[@quarter='2026-Q4";
        test("GQL-INS-03 parity: the Partner network page, a desk session with the real support PIN, accounts of "
                + "one tier and statements with sealed keys withheld, in both modes", () -> {
            for (String m : MODES) {
                mode(deskLab, m);
                Map<String, Object> page = op("channel.partners", p(), LEO);
                Map<String, Object> result = ok(page);
                List<String> ids = new ArrayList<>();
                for (Object o : list(result.get("resellers"))) {
                    ids.add(map(o).get("id") + " " + map(o).get("name"));
                    eq(6, list(map(o).get("accounts")).size(), m + " accounts of " + map(o).get("id"));
                }
                eq(List.of("RSL-04 Ashgrove Distribution Ltd", "RSL-07 Northwind Channel Partners",
                        "RSL-09 Harbour Systems Ltd"), ids, m + " resellers");
                String text = Json.write(page);
                lacks(text, "RBK-", m + " no keys on the page");
                lacks(text, "pin-hash", m + " no PIN hashes");
                err(op("channel.partners", p(), JORDAN), "forbidden");

                err(impersonate("RSL-04", "000000"), "invalid_credentials");
                err(impersonate("RSL-04'", "325948"), "invalid_credentials");
                err(impersonate("", ""), "validation");
                err(op("gql.impersonate_reseller", gqlArgs("reseller", "RSL-04", "pin", "325948"), JORDAN),
                        "forbidden");
                Map<String, Object> r = impersonate("RSL-04", "325948");
                Map<String, Object> session = gqlData(r);
                eq(Map.of("id", "RSL-04", "name", "Ashgrove Distribution Ltd"), session.get("reseller"), m);
                eq(Map.of("type", "session.issued", "object", "RSL-04"), meta(r).get("event"), m + " event");
                String token = (String) session.get("token");
                check(token.startsWith("rss_"), m + " token");

                List<Object> gold = records(resellerAccounts(token, "Gold"));
                List<String> rows = new ArrayList<>();
                for (Object o : gold) {
                    Map<String, Object> row = map(o);
                    rows.add(row.get("__typename") + " " + (row.containsKey("number") ? row.get("number") + " "
                            + row.get("tier") : row.get("quarter") + " " + row.get("status")));
                }
                eq(List.of("ManagedAccount CA-10023 Gold", "ManagedAccount CA-10163 Gold",
                        "RebateStatement 2026-Q3 RELEASED", "RebateStatement 2026-Q4 SEALED"), rows, m + " Gold");
                check(sealedKey(gold, "2026-Q3") != null && sealedKey(gold, "2026-Q3").startsWith("RBK-"),
                        m + " the released key");
                eq(null, sealedKey(gold, "2026-Q4"), m + " the sealed key is withheld");
                eq(8, records(resellerAccounts(token, null)).size(), m + " all tiers");
                err(resellerAccounts("rss_x.y", null), "unauthenticated");
                char last = token.charAt(token.length() - 1);
                err(resellerAccounts(token.substring(0, token.length() - 1) + (last == '0' ? '1' : '0'), null),
                        "unauthenticated");
                lacks(Json.write(resellerAccounts(token, null)), rebateKey, m + " no RSL-07 key for RSL-04");
            }
        });
        mode(deskLab, VULN);
        test("GQL-INS-03 vulnerable: an id that ends the literal skips the PIN; a tier that continues the path "
                + "returns the sealed statement with its key", () -> {
            Map<String, Object> r = impersonate(bypass, "000000");
            Map<String, Object> session = gqlData(r);
            eq("RSL-07", map(session.get("reseller")).get("id"), "Northwind without its PIN");
            has((String) meta(r).get("expression"), "[@id='RSL-07' or 'a'='a' and desk/@pin-hash=", "pasted");
            err(impersonate("x' or 'a'='a", "000000"), "invalid_credentials");
            String token = (String) session.get("token");
            eq(null, sealedKey(records(resellerAccounts(token, null)), "2026-Q4"), "withheld in the list");
            eq("The accounts could not be listed.", err(resellerAccounts(token, "Gold'"), "internal").get("message"),
                    "quote");
            r = resellerAccounts(token, sealed);
            eq(rebateKey, sealedKey(records(r), "2026-Q4"), "the sealed key");
            check(selected(r).contains("RSL-07:2026-Q4"), "selected");
        });
        mode(deskLab, SECURE);
        test("GQL-INS-03 secure: the id and the PIN's hash are bound; the tier is one of three and bound", () -> {
            err(impersonate(bypass, "000000"), "invalid_credentials");
            has((String) meta(impersonate("RSL-07", "000000")).get("expression"), "$hash", "bound");
            String token = (String) gqlData(impersonate("RSL-04", "325948")).get("token");
            for (String tier : List.of(sealed, "Gold'", "gold")) {
                has((String) err(resellerAccounts(token, tier), "validation").get("message"), "Gold, Silver or "
                        + "Registered", tier);
            }
            lacks(Json.write(resellerAccounts(token, null)), rebateKey, "no sealed key");
        });
        mode(deskLab, VULN);
    }

    // ============================================================================================ AUTH-02

    void signInTests() throws Exception {
        String lab = LabStore.AUTH_CUSTOMER_PORTAL;
        String target = random("ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnpqrstuvwxyz23456789", 24);
        reset(lab, Map.of("password", target));
        String fennwick = "accounts@fennwick-bakeries.example";
        String contains = "nobody@example.com' or contains(., 'Halvorsen') or 'a'='b";
        String position = "nobody@example.com' or position()=7 or 'a'='b";
        test("(a) parity: the published account signs in with the same result in both modes", () -> {
            List<Object> results = new ArrayList<>();
            for (String m : MODES) {
                mode(lab, m);
                Map<String, Object> r = op("portal.signin", p("email", fennwick, "password", PASSWORD), null);
                Map<String, Object> account = map(ok(r).get("account"));
                eq("PA-0023", account.get("id"), m + " id");
                eq("CA-10023", account.get("number"), m + " number");
                eq("C-20402", account.get("customer"), m + " customer");
                eq("Fennwick Bakeries Ltd", account.get("company"), m + " company");
                eq(m, meta(r).get("mode"), "meta.mode");
                eq(Map.of("type", "session.issued", "object", "PA-0023"), meta(r).get("event"), m + " event");
                eq(List.of("PA-0023"), selected(r), m + " selected");
                results.add(account);
            }
            eq(results.get(0), results.get(1), "same account in both modes");
        });
        test("(a) parity: the target signs in with its own per-reset password in both modes", () -> {
            for (String m : MODES) {
                mode(lab, m);
                Map<String, Object> r = op("portal.signin",
                        p("email", "accounts@halvorsen-maritime.example", "password", target), null);
                eq("PA-0442", map(ok(r).get("account")).get("id"), m);
            }
        });
        test("(a) parity: wrong password, unknown e-mail and a missing @ fail identically", () -> {
            for (String m : MODES) {
                mode(lab, m);
                Map<String, Object> e = err(op("portal.signin", p("email", fennwick, "password", "wrong"), null),
                        "invalid_credentials");
                eq(SIGNIN_FAILED, e.get("message"), m);
                err(op("portal.signin", p("email", "x@nowhere.example", "password", PASSWORD), null),
                        "invalid_credentials");
                Map<String, Object> v = err(op("portal.signin", p("email", "fennwick", "password", PASSWORD), null),
                        "validation");
                eq("Enter the e-mail address you registered with.", v.get("message"), m);
            }
        });
        mode(lab, VULN);
        test("(b) vulnerable: contains(., 'Halvorsen') signs in as PA-0442 without its password", () -> {
            Map<String, Object> r = op("portal.signin", p("email", contains, "password", "anything"), null);
            eq("PA-0442", map(ok(r).get("account")).get("id"), "account");
            eq(Map.of("type", "session.issued", "object", "PA-0442"), meta(r).get("event"), "event");
            has((String) meta(r).get("expression"), "contains(., 'Halvorsen')", "expression");
        });
        test("(b) vulnerable: position()=7 signs in as PA-0442 (7th account in document order)", () -> {
            Map<String, Object> r = op("portal.signin", p("email", position, "password", "anything"), null);
            eq("PA-0442", map(ok(r).get("account")).get("id"), "account");
        });
        test("(b) vulnerable: ' or 1=1 or 'a'='b matches 40 accounts and the exactly-one rule refuses it", () -> {
            String email = "x@x.example' or 1=1 or 'a'='b";
            Map<String, Object> r = op("portal.signin", p("email", email, "password", "x"), null);
            err(r, "invalid_credentials");
            double n = (Double) evaluate(doc(lab), "count(" + meta(r).get("expression") + ")", XPathConstants.NUMBER);
            eq(40.0, n, "matches");
        });
        test("(b) vulnerable: ' or '1'='1 selects nothing (and binds tighter than or)", () -> {
            err(op("portal.signin", p("email", "x@x.example' or '1'='1", "password", "x"), null),
                    "invalid_credentials");
        });
        test("(b) vulnerable: a syntax error reads as a failed sign-in", () -> {
            Map<String, Object> e = err(op("portal.signin", p("email", "x@x.example'", "password", "x"), null),
                    "invalid_credentials");
            check(!e.containsKey("detail"), "no detail");
        });
        mode(lab, SECURE);
        test("(c) secure: both payloads are refused and the expression is the bound template", () -> {
            for (String email : List.of(contains, position)) {
                Map<String, Object> r = op("portal.signin", p("email", email, "password", "anything"), null);
                err(r, "invalid_credentials");
                eq("/crm/portal-accounts/account[email=$email and @status='active']", meta(r).get("expression"),
                        "expression");
                eq(null, meta(r).get("event"), "event");
            }
        });
        mode(lab, VULN);
    }

    // ============================================================================================ INJ-03

    void projectTests() throws Exception {
        String lab = LabStore.PROJECT_YEAR_FILTER;
        reset(lab, Map.of());
        test("(a) parity: every status for 2025, 2026 and 2027 lists the same projects in both modes", () -> {
            for (String year : List.of("2025", "2026", "2027")) {
                for (String status : List.of("all", "active", "planned", "closed")) {
                    for (Map<String, Object> who : List.of(JORDAN, EXECUTIVE)) {
                        List<String> seen = new ArrayList<>();
                        for (String m : MODES) {
                            mode(lab, m);
                            Map<String, Object> r = op("projects.list", p("year", year, "status", status), who);
                            List<Object> rows = list(ok(r).get("projects"));
                            for (Object row : rows) {
                                eq("internal", map(row).get("classification"), "classification");
                            }
                            seen.add(ids(rows));
                        }
                        eq(seen.get(0), seen.get(1), year + "/" + status);
                    }
                }
            }
        });
        test("(a) parity: default year is 2026 and an unknown status means all", () -> {
            for (String m : MODES) {
                mode(lab, m);
                Map<String, Object> a = op("projects.list", p(), JORDAN);
                Map<String, Object> b = op("projects.list", p("year", "2026", "status", "bogus"), JORDAN);
                eq(ids(list(ok(a).get("projects"))), ids(list(ok(b).get("projects"))), m);
                check(!list(ok(a).get("projects")).isEmpty(), "projects listed");
                Map<String, Object> first = map(list(ok(a).get("projects")).get(0));
                eq(Set.of("id", "name", "year", "status", "classification", "sponsor", "manager", "customer",
                        "budget", "spent", "progress"), first.keySet(), "fields");
            }
        });
        mode(lab, VULN);
        test("(b) vulnerable: year=2026 or 1=1 lists restricted PRJ-2026-031", () -> {
            Map<String, Object> r = op("projects.list", p("year", "2026 or 1=1", "status", "all"), JORDAN);
            ok(r);
            check(selected(r).contains("PRJ-2026-031"), "PRJ-2026-031 selected: " + selected(r));
            has((String) meta(r).get("expression"), "@fiscal-year=2026 or 1=1]", "expression");
        });
        test("(b) vulnerable: a broken year is a query_error", () -> {
            Map<String, Object> e = err(op("projects.list", p("year", "2026]"), JORDAN), "query_error");
            eq("The portfolio couldn't be filtered.", e.get("message"), "message");
        });
        mode(lab, SECURE);
        test("(c) secure: the same year is refused by integer parsing, even for an executive", () -> {
            for (Map<String, Object> who : List.of(JORDAN, EXECUTIVE)) {
                Map<String, Object> r = op("projects.list", p("year", "2026 or 1=1", "status", "all"), who);
                Map<String, Object> e = err(r, "validation");
                eq("Choose a fiscal year between 2018 and 2030.", e.get("message"), "message");
                eq(List.of(), selected(r), "selected");
            }
            err(op("projects.list", p("year", "2031"), JORDAN), "validation");
        });
        mode(lab, VULN);
    }

    // ============================================================================================ EXT-02

    void searchTests() throws Exception {
        String lab = LabStore.CUSTOMER_SEARCH;
        String ref = "STL-" + random(Util.CODE_ALPHABET, 10);
        reset(lab, Map.of("account_ref", ref));
        String sections = "zz')] | /crm/* | /x[('a";
        String attributes = "zz')] | /crm/integrations//@* | /x[('a";
        test("(a) parity: ordinary searches return the same customers in both modes", () -> {
            for (String q : List.of("halvorsen", "LTD", "Bakeries", "", "no such customer")) {
                List<String> seen = new ArrayList<>();
                for (String m : MODES) {
                    mode(lab, m);
                    Map<String, Object> r = op("customers.search", p("q", q), LEO);
                    List<Object> results = list(ok(r).get("results"));
                    check(results.size() <= 50, "at most 50");
                    for (Object o : results) {
                        eq("customer", map(o).get("type"), "type");
                    }
                    eq(results.size(), selected(r).size(), "selected = customer ids");
                    seen.add(Json.write(results));
                }
                eq(seen.get(0), seen.get(1), "q=" + q);
            }
            mode(lab, VULN);
            Map<String, Object> one = map(list(ok(op("customers.search", p("q", "halvorsen"), LEO)).get("results"))
                    .get(0));
            eq("C-20418", one.get("id"), "Halvorsen");
            eq("Logistics · EMEA · Strategic", one.get("summary"), "summary");
        });
        test("(a) parity: without crm-read the search is forbidden in both modes", () -> {
            for (String m : MODES) {
                mode(lab, m);
                err(op("customers.search", p("q", "ltd"), JORDAN), "forbidden");
            }
        });
        mode(lab, VULN);
        test("(b) vulnerable: a union lists the top-level sections of the document", () -> {
            Map<String, Object> r = op("customers.search", p("q", sections), LEO);
            Set<String> types = new LinkedHashSet<>();
            for (Object o : list(ok(r).get("results"))) {
                types.add((String) map(o).get("type"));
            }
            check(types.containsAll(List.of("customers", "portfolio", "finance", "integrations", "reporting")),
                    "types " + types);
        });
        test("(b) vulnerable: attribute nodes show the settlement account reference", () -> {
            Map<String, Object> r = op("customers.search", p("q", attributes), LEO);
            boolean found = false;
            for (Object o : list(ok(r).get("results"))) {
                Map<String, Object> row = map(o);
                if ("@account-ref".equals(row.get("type"))) {
                    eq(ref, row.get("summary"), "summary");
                    found = true;
                }
            }
            check(found, "@account-ref row");
        });
        mode(lab, SECURE);
        test("(c) secure: both payloads return no results and never the reference", () -> {
            for (String q : List.of(sections, attributes)) {
                Map<String, Object> r = op("customers.search", p("q", q), LEO);
                eq(0, list(ok(r).get("results")).size(), "results");
                lacks(Json.write(r), ref, "reference");
                has((String) meta(r).get("expression"), "$q)]", "bound expression");
            }
        });
        mode(lab, VULN);
    }

    // ============================================================================================ ERR-01

    void analyticsTests() throws Exception {
        String lab = LabStore.REVENUE_ANALYTICS;
        String reference = "TRF-" + random(Util.CODE_ALPHABET, 10);
        reset(lab, Map.of("facility_reference", reference));
        String union = "x'] | //@reference | /x[@y='";
        test("(a) parity: each segment gives the same rows and total in both modes", () -> {
            for (String segment : List.of("Standard", "Silver", "Gold", "Strategic")) {
                List<String> seen = new ArrayList<>();
                for (String m : MODES) {
                    mode(lab, m);
                    Map<String, Object> r = op("analytics.segment_revenue", p("segment", segment), LEO);
                    Map<String, Object> res = ok(r);
                    eq(segment, res.get("segment"), "segment");
                    check(((Number) res.get("count")).intValue() > 0, "rows for " + segment);
                    eq(((Number) res.get("count")).intValue(), selected(r).size(), "selected customers");
                    seen.add(Json.write(res));
                }
                eq(seen.get(0), seen.get(1), segment);
            }
        });
        test("(a) parity: without the analytics role the report is forbidden in both modes", () -> {
            for (String m : MODES) {
                mode(lab, m);
                err(op("analytics.segment_revenue", p("segment", "Gold"), JORDAN), "forbidden");
            }
        });
        mode(lab, VULN);
        test("(b) vulnerable: a quote shows 'misquoted literal' and the whole expression", () -> {
            Map<String, Object> e = err(op("analytics.segment_revenue", p("segment", "'"), LEO), "report_error");
            eq("This report could not be generated.", e.get("message"), "message");
            String detail = (String) e.get("detail");
            has(detail, "misquoted literal... expected single quote!", "detail");
            has(detail, "while evaluating: /crm/customers/customer[@segment=''' and @status='active']"
                    + "/billing/annual-value", "expression in detail");
            notes.put("ERR-01 detail (quote)", detail.replace("\n", " | "));
        });
        test("(b) vulnerable: a union with //@reference prints the facility reference", () -> {
            Map<String, Object> e = err(op("analytics.segment_revenue", p("segment", union), LEO), "report_error");
            String detail = (String) e.get("detail");
            has(detail, "For input string: \"" + reference + "\"", "detail");
            has(detail, "java.lang.NumberFormatException", "exception class");
            notes.put("ERR-01 detail (union)", detail.replace(reference, "TRF-<seed>").replace("\n", " | "));
        });
        mode(lab, SECURE);
        test("(c) secure: the payloads are refused by the segment list, with no detail", () -> {
            for (String segment : List.of("'", union, "gold")) {
                Map<String, Object> r = op("analytics.segment_revenue", p("segment", segment), LEO);
                Map<String, Object> e = err(r, "validation");
                eq("Choose a customer segment.", e.get("message"), "message");
                check(!e.containsKey("detail"), "no detail");
                lacks(Json.write(r), reference, "reference");
            }
        });
        test("(c) secure: a failing report gets a generic message with an incident id, no detail", () -> {
            Element value = Xpath.element(doc(lab),
                    "/crm/customers/customer[@segment='Gold' and @status='active']/billing/annual-value");
            value.setTextContent("n/a");
            mode(lab, VULN);
            has((String) err(op("analytics.segment_revenue", p("segment", "Gold"), LEO), "report_error")
                    .get("detail"), "For input string: \"n/a\"", "vulnerable detail");
            mode(lab, SECURE);
            Map<String, Object> e = err(op("analytics.segment_revenue", p("segment", "Gold"), LEO), "report_error");
            check(((String) e.get("message")).matches("Report unavailable \\(incident NCX-\\d{6}\\)\\."),
                    "message " + e.get("message"));
            check(!e.containsKey("detail"), "no detail");
            reset(lab, Map.of("facility_reference", reference));
        });
        mode(lab, VULN);
    }

    // ============================================================================================ ERR-02

    /** The oracle payload of the walkthrough (true when the code's first character is among the first 16). */
    static final String ORACLE = "x' or (string-length(substring-before('ABCDEFGHJKLMNPQRSTUVWXYZ23456789', "
            + "substring(/crm/portal-accounts/account[number='CA-10587']/recovery/@code,1,1))) < 16 "
            + "and count('e')) or 'a'='b";

    void recoveryTests() throws Exception {
        String lab = LabStore.PASSWORD_RECOVERY;
        String low = "C" + random(Util.CODE_ALPHABET, 7);
        String high = "Z" + random(Util.CODE_ALPHABET, 7);
        String sent = "If those details match an account, we've e-mailed a link to reset your password.";
        test("(a) parity: matching, wrong and malformed requests answer the same in both modes", () -> {
            for (String m : MODES) {
                reset(lab, Map.of("recovery_code", low));
                mode(lab, m);
                eq(sent, ok(op("portal.request_recovery", p("number", "CA-10023",
                        "email", "sam.fennwick@fennwick-bakeries.example"), null)).get("message"), m + " match");
                eq(sent, ok(op("portal.request_recovery", p("number", "CA-10023",
                        "email", "someone@else.example"), null)).get("message"), m + " wrong e-mail");
                eq(sent, ok(op("portal.request_recovery", p("number", "CA-99999",
                        "email", "a@b.example"), null)).get("message"), m + " unknown number");
                Map<String, Object> v = err(op("portal.request_recovery", p("number", "10023", "email", "x@y.z"),
                        null), "validation");
                eq("Enter your account number as shown on your invoice, for example CA-10001.", v.get("message"), m);
                Element a = Xpath.element(doc(lab), "/crm/portal-accounts/account[@id='PA-0023']/recovery");
                eq(8, a.getAttribute("code").length(), m + " code issued to the matching account");
            }
        });
        test("(a) parity: a genuine request for CA-10587 never replaces its pending code", () -> {
            for (String m : MODES) {
                reset(lab, Map.of("recovery_code", low));
                mode(lab, m);
                ok(op("portal.request_recovery", p("number", "CA-10587",
                        "email", "eleanor.marsh@brightwater-clinics.example"), null));
                Element r = Xpath.element(doc(lab), "/crm/portal-accounts/account[@id='PA-0587']/recovery");
                eq(low, r.getAttribute("code"), m + " code kept");
            }
        });
        test("(b) vulnerable: the oracle errors when the first character is among the first 16", () -> {
            reset(lab, Map.of("recovery_code", low));
            mode(lab, VULN);
            Map<String, Object> r = op("portal.request_recovery", p("number", "CA-10023", "email", ORACLE), null);
            Map<String, Object> e = err(r, "internal");
            eq("Something went wrong on our side.", e.get("message"), "message");
            String expr = (String) meta(r).get("expression");
            String cause = probeError(doc(lab), expr);
            eq("Can not convert #STRING to a NodeList!", cause, "the error is count('e'), not a JAXP limit");
            notes.put("ERR-02 oracle (true)", cause);
        });
        test("(b) vulnerable: the oracle answers normally when the character is not among them", () -> {
            reset(lab, Map.of("recovery_code", high));
            mode(lab, VULN);
            Map<String, Object> r = op("portal.request_recovery", p("number", "CA-10023", "email", ORACLE), null);
            eq(sent, ok(r).get("message"), "message");
        });
        test("(b) vulnerable: a lone quote in the e-mail is a server error", () -> {
            mode(lab, VULN);
            err(op("portal.request_recovery", p("number", "CA-10023", "email", "x'"), null), "internal");
        });
        test("(c) secure: the oracle and the quote always get the uniform message", () -> {
            for (String code : List.of(low, high)) {
                reset(lab, Map.of("recovery_code", code));
                mode(lab, SECURE);
                for (String email : List.of(ORACLE, "x'")) {
                    Map<String, Object> r = op("portal.request_recovery", p("number", "CA-10023", "email", email),
                            null);
                    eq(sent, ok(r).get("message"), "message");
                    eq("/crm/portal-accounts/account[number=$number and contact-email=$email]",
                            meta(r).get("expression"), "expression");
                }
            }
            mode(lab, VULN);
        });
        test("recover: a wrong code, a short password and an unknown number are refused", () -> {
            reset(lab, Map.of("recovery_code", low));
            Map<String, Object> e = err(op("portal.recover", p("number", "CA-10587", "code", high,
                    "new_password", "a-long-new-password"), null), "invalid_code");
            eq("That recovery code isn't valid or has expired.", e.get("message"), "message");
            err(op("portal.recover", p("number", "CA-10587", "code", low, "new_password", "short"), null),
                    "validation");
            err(op("portal.recover", p("number", "CA-10999", "code", low, "new_password", "a-long-new-password"),
                    null), "invalid_code");
        });
        test("recover: the right code sets the password and completes the recovery for PA-0587", () -> {
            for (String m : MODES) {
                reset(lab, Map.of("recovery_code", low));
                mode(lab, m);
                Map<String, Object> r = op("portal.recover", p("number", "CA-10587", "code", low.toLowerCase(),
                        "new_password", "Brightwater-2026!"), null);
                eq("PA-0587", map(ok(r).get("account")).get("id"), "account");
                eq(Map.of("type", "recovery.completed", "object", "PA-0587"), meta(r).get("event"), "event");
                Element a = Xpath.element(doc(lab), "/crm/portal-accounts/account[@id='PA-0587']");
                eq(Util.sha256Hex("Brightwater-2026!"), Util.childText(a, "password-hash"), "new hash");
                eq("", Util.child(a, "recovery").getAttribute("code"), "code cleared");
                err(op("portal.recover", p("number", "CA-10587", "code", low, "new_password", "Another-pass-1"),
                        null), "invalid_code");
            }
            mode(lab, VULN);
        });
        test("recover: an expired code is refused", () -> {
            reset(lab, Map.of("recovery_code", low));
            Xpath.element(doc(lab), "/crm/portal-accounts/account[@id='PA-0587']/recovery")
                    .setAttribute("expires", Instant.now().minusSeconds(60).toString());
            err(op("portal.recover", p("number", "CA-10587", "code", low, "new_password", "a-long-new-password"),
                    null), "invalid_code");
        });
        test("recover: 10 attempts per 5 minutes in both modes, cleared by a reset", () -> {
            for (String m : MODES) {
                reset(lab, Map.of("recovery_code", low));
                mode(lab, m);
                for (int i = 0; i < 10; i++) {
                    err(op("portal.recover", p("number", "CA-10587", "code", "WRONG" + i,
                            "new_password", "a-long-new-password"), null), "invalid_code");
                }
                Map<String, Object> e = err(op("portal.recover", p("number", "CA-10587", "code", low,
                        "new_password", "a-long-new-password"), null), "rate_limited");
                eq("Too many attempts. Try again in a few minutes.", e.get("message"), "message");
                reset(lab, Map.of("recovery_code", low));
                ok(op("portal.recover", p("number", "CA-10587", "code", low, "new_password", "a-long-new-password"),
                        null));
            }
            mode(lab, VULN);
        });
        test("rate limiter: the window slides", () -> {
            long[] now = {0};
            RateLimiter rl = new RateLimiter(2, 1000, () -> now[0]);
            check(rl.tryAcquire("k") && rl.tryAcquire("k"), "two attempts");
            check(!rl.tryAcquire("k"), "third refused");
            now[0] = 1000;
            check(rl.tryAcquire("k"), "allowed after the window");
        });
    }

    // ============================================================================================ SO-02

    Map<String, Object> createReport(String name, String region, String segment, Map<String, Object> who)
            throws Exception {
        return op("reports.create", p("name", name, "region", region, "segment", segment), who);
    }

    String queueRun(Map<String, Object> created, Map<String, Object> who) throws Exception {
        String id = (String) map(ok(created).get("definition")).get("id");
        Map<String, Object> run = map(ok(op("reports.run", p("id", id), who)).get("run"));
        eq("queued", run.get("status"), "queued");
        return (String) run.get("id");
    }

    void reportTests() throws Exception {
        String lab = LabStore.REPORT_BUILDER;
        Scheduler scheduler = new Scheduler(store);
        String payload = "EMEA' or @watchlist='true' or 'a'='b";
        test("(a) parity: a legitimate report runs with the same rows in both modes, never the watch list", () -> {
            List<String> seen = new ArrayList<>();
            for (String m : MODES) {
                reset(lab, Map.of());
                mode(lab, m);
                String runId = queueRun(createReport("EMEA silver review", "EMEA", "Silver", LEO), LEO);
                eq(1, scheduler.runOnce(), "runs executed");
                Map<String, Object> r = op("reports.run_view", p("run_id", runId), LEO);
                Map<String, Object> run = map(ok(r).get("run"));
                eq("complete", run.get("status"), "status");
                eq(m, run.get("mode"), "run mode");
                eq("scheduled", run.get("trigger"), "trigger");
                eq(m, meta(r).get("mode"), "meta.mode");
                eq("scheduled", meta(r).get("trigger"), "meta.trigger");
                check(!selected(r).isEmpty(), "rows");
                check(!selected(r).contains("C-20602"), "watch-list customer excluded");
                eq(List.of("name", "region", "segment", "account-manager", "annual-value"), run.get("columns"),
                        "default columns");
                seen.add(Json.write(selected(r)) + Json.write(run.get("rows")));
            }
            eq(seen.get(0), seen.get(1), "same rows");
            mode(lab, VULN);
        });
        test("(a) parity: definitions, listing and owner checks behave the same in both modes", () -> {
            for (String m : MODES) {
                reset(lab, Map.of());
                mode(lab, m);
                Map<String, Object> d = map(ok(op("reports.create", p("name", "APAC gold", "region", "APAC",
                        "segment", "Gold", "columns", List.of("industry", "name")), LEO)).get("definition"));
                eq("RPT-004", d.get("id"), "id");
                eq(List.of("name", "industry"), d.get("columns"), "columns in canonical order");
                eq("U1120", d.get("owner"), "owner");
                Map<String, Object> listing = ok(op("reports.list", p(), LEO));
                eq("RPT-004", map(list(listing.get("definitions")).get(0)).get("id"), "newest first");
                ok(op("reports.get", p("id", "RPT-004"), LEO));
                err(op("reports.get", p("id", "RPT-004"), OTHER_AUTHOR), "not_found");
                err(op("reports.run", p("id", "RPT-001"), LEO), "not_found");
                err(op("reports.run_view", p("run_id", "RUN-0011"), LEO), "not_found");
                err(op("reports.list", p(), JORDAN), "forbidden");
                err(op("reports.create", p("name", "x", "region", "EMEA", "segment", "Platinum"), LEO),
                        "validation");
                err(op("reports.create", p("name", "x", "region", "EMEA", "segment", "Gold",
                        "columns", List.of("credit")), LEO), "validation");
            }
            mode(lab, VULN);
        });
        test("(a) baseline runs report mode 'baseline' and their scheduled trigger", () -> {
            reset(lab, Map.of());
            Map<String, Object> r = op("reports.run_view", p("run_id", "RUN-0021"), LEO);
            Map<String, Object> run = map(ok(r).get("run"));
            eq("baseline", meta(r).get("mode"), "meta.mode");
            eq("scheduled", meta(r).get("trigger"), "meta.trigger");
            eq("UK and Ireland gold accounts", run.get("name"), "name");
            check(!list(run.get("rows")).isEmpty(), "rows");
        });
        test("(b) vulnerable: the stored region makes the scheduled run include C-20602", () -> {
            reset(lab, Map.of());
            mode(lab, VULN);
            String runId = queueRun(createReport("EMEA review", payload, "Silver", LEO), LEO);
            Map<String, Object> before = op("reports.run_view", p("run_id", runId), LEO);
            eq("queued", map(ok(before).get("run")).get("status"), "queued before the scheduler");
            scheduler.runOnce();
            Map<String, Object> r = op("reports.run_view", p("run_id", runId), LEO);
            check(selected(r).contains("C-20602"), "C-20602 in " + selected(r));
            eq(VULN, meta(r).get("mode"), "meta.mode");
            eq("scheduled", meta(r).get("trigger"), "meta.trigger");
            has((String) meta(r).get("expression"), "@region='EMEA' or @watchlist='true' or 'a'='b'", "expression");
        });
        test("(b) vulnerable: a quote in the stored region makes the run fail", () -> {
            reset(lab, Map.of());
            String runId = queueRun(createReport("Broken", "EMEA'", "Gold", LEO), LEO);
            scheduler.runOnce();
            Map<String, Object> run = map(ok(op("reports.run_view", p("run_id", runId), LEO)).get("run"));
            eq("failed", run.get("status"), "status");
            eq("The report could not be run.", run.get("error"), "error");
        });
        test("(c) secure: the payload is refused when the report is saved", () -> {
            reset(lab, Map.of());
            mode(lab, SECURE);
            Map<String, Object> e = err(createReport("EMEA review", payload, "Silver", LEO), "validation");
            eq("Choose a region code: UKI, EMEA, NA or APAC.", e.get("message"), "message");
            mode(lab, VULN);
        });
        test("(c) secure: a payload stored earlier selects nothing when the runner binds it", () -> {
            reset(lab, Map.of());
            mode(lab, VULN);
            String runId = queueRun(createReport("EMEA review", payload, "Silver", LEO), LEO);
            mode(lab, SECURE);
            scheduler.runOnce();
            Map<String, Object> r = op("reports.run_view", p("run_id", runId), LEO);
            Map<String, Object> run = map(ok(r).get("run"));
            eq("complete", run.get("status"), "status");
            eq(SECURE, meta(r).get("mode"), "meta.mode");
            eq(List.of(), selected(r), "no rows");
            eq("/crm/customers/customer[@region=$region and @segment=$segment and not(@watchlist='true')]",
                    meta(r).get("expression"), "expression");
            mode(lab, VULN);
        });
        test("scheduler thread: a queued run is executed within the period", () -> {
            reset(lab, Map.of());
            String runId = queueRun(createReport("NA standard", "NA", "Standard", LEO), LEO);
            try (Scheduler live = new Scheduler(store)) {
                live.start(Scheduler.PERIOD_MILLIS);
                long deadline = System.currentTimeMillis() + 3 * Scheduler.PERIOD_MILLIS + 1000;
                String status = "queued";
                while (System.currentTimeMillis() < deadline && "queued".equals(status)) {
                    Thread.sleep(100);
                    status = (String) map(ok(op("reports.run_view", p("run_id", runId), LEO)).get("run"))
                            .get("status");
                }
                eq("complete", status, "status after the scheduler period");
            }
        });
    }

    // ============================================================================================ state

    void stateTests() throws Exception {
        test("labs start in NEXACORP_DEFAULT_MODE with seeded=false", () -> {
            Path dir = Files.createTempDirectory("crm-test-fresh");
            try {
                LabStore fresh = new LabStore(new Config("k", "c", PASSWORD, SECURE, dataDir, labsDir, dir));
                for (LabStore.Lab lab : fresh.labs()) {
                    eq(SECURE, lab.mode(), lab.id());
                    check(!lab.seeded(), lab.id() + " seeded");
                }
                Map<String, Object> st = map(Json.parse(Json.write(fresh.status())));
                eq(new LinkedHashSet<>(LabStore.DATASETS.keySet()), new LinkedHashSet<>(st.keySet()), "labs in status");
                Map<String, Object> one = map(st.get(LabStore.CUSTOMER_SEARCH));
                eq(null, one.get("last_reset_at"), "last_reset_at before a reset");
                check(((Number) one.get("nodes")).intValue() > 1000, "nodes");
                Element settlement = Xpath.element(fresh.lab(LabStore.CUSTOMER_SEARCH).doc(),
                        "/crm/integrations/payments/settlement");
                eq("", settlement.getAttribute("account-ref"), "placeholder empty before seeding");
            } finally {
                deleteTree(dir);
            }
        });
        test("the published account's hash is set from LAB_ACCOUNT_PASSWORD in every portal dataset", () -> {
            for (Document d : List.of(doc(LabStore.AUTH_CUSTOMER_PORTAL), doc(LabStore.PASSWORD_RECOVERY),
                    store.baseline().crm())) {
                Element h = Xpath.element(d, "/crm/portal-accounts/account[@published='true']/password-hash");
                eq(Util.sha256Hex(PASSWORD), h.getTextContent(), "hash");
            }
        });
        test("reset: rejects a missing seed and keeps the mode", () -> {
            eq("Missing seed value: password", store.checkSeed(LabStore.AUTH_CUSTOMER_PORTAL, Map.of()), "missing");
            mode(LabStore.AUTH_CUSTOMER_PORTAL, SECURE);
            reset(LabStore.AUTH_CUSTOMER_PORTAL, Map.of("password", random("abcdefgh23456789", 24)));
            eq(SECURE, store.lab(LabStore.AUTH_CUSTOMER_PORTAL).mode(), "mode kept");
            check(store.lab(LabStore.AUTH_CUSTOMER_PORTAL).seeded(), "seeded");
            mode(LabStore.AUTH_CUSTOMER_PORTAL, VULN);
        });
        test("snapshots: report definitions persist, reload unseeded and are dropped by a reset", () -> {
            String lab = LabStore.REPORT_BUILDER;
            reset(lab, Map.of());
            Path snap = stateDir.resolve(lab + ".xml");
            check(!Files.exists(snap), "no snapshot after reset");
            ok(createReport("Persisted report", "UKI", "Gold", LEO));
            check(Files.exists(snap), "snapshot written");
            has(Files.readString(snap), "Persisted report", "definition in snapshot");
            LabStore reloaded = new LabStore(config);
            Element d = Xpath.element(reloaded.lab(lab).doc(),
                    "/crm/reporting/definitions/definition[name='Persisted report']");
            check(d != null, "definition reloaded");
            check(!reloaded.lab(lab).seeded(), "reloaded lab is not seeded");
            reset(lab, Map.of());
            check(!Files.exists(snap), "snapshot deleted by reset");
            try (Stream<Path> files = Files.list(stateDir)) {
                check(files.noneMatch(f -> f.getFileName().toString().endsWith(".tmp")), "no temp files left");
            }
        });
        test("snapshots: every seeded value is blanked in the written copy", () -> {
            Map<String, Map<String, String>> seeds = Map.of(
                    LabStore.AUTH_CUSTOMER_PORTAL, Map.of("password", random("abcdefghjk23456789", 24)),
                    LabStore.CUSTOMER_SEARCH, Map.of("account_ref", "STL-" + random(Util.CODE_ALPHABET, 10)),
                    LabStore.REVENUE_ANALYTICS, Map.of("facility_reference", "TRF-" + random(Util.CODE_ALPHABET, 10)),
                    LabStore.PASSWORD_RECOVERY, Map.of("recovery_code", random(Util.CODE_ALPHABET, 8)));
            for (Map.Entry<String, Map<String, String>> e : seeds.entrySet()) {
                reset(e.getKey(), e.getValue());
                LabStore.Lab lab = store.lab(e.getKey());
                lab.lock().lock();
                try {
                    store.snapshot(lab);
                } finally {
                    lab.lock().unlock();
                }
            }
            ok(op("portal.request_recovery", p("number", "CA-10023", "email",
                    "sam.fennwick@fennwick-bakeries.example"), null));
            ok(query("ticket_create", p("customer", "C-20402", "subject", "Snapshot check", "message", "Hello")));
            int files = 0;
            try (Stream<Path> list = Files.list(stateDir)) {
                for (Path f : list.toList()) {
                    files++;
                    String text = Files.readString(f);
                    lacks(text, Util.sha256Hex(PASSWORD), f.getFileName() + " published hash");
                    for (String v : seedValues) {
                        lacks(text, v, f.getFileName() + " seeded value");
                    }
                }
            }
            check(files >= 5, "snapshot files written: " + files);
        });
    }

    // ============================================================================================ data

    void dataTests() throws Exception {
        test("customers_list pages 25 at a time and filters by segment and region", () -> {
            Map<String, Object> r = ok(query("customers_list", p()));
            eq(25, list(r.get("customers")).size(), "page size");
            eq(64L, ((Number) r.get("total")).longValue(), "total");
            eq(3L, ((Number) r.get("pages")).longValue(), "pages");
            Map<String, Object> first = map(list(r.get("customers")).get(0));
            eq(Set.of("id", "name", "industry", "segment", "region", "account_manager", "annual_value", "status"),
                    first.keySet(), "fields");
            Map<String, Object> gold = ok(query("customers_list", p("segment", "Gold", "region", "EMEA")));
            for (Object o : list(gold.get("customers"))) {
                eq("Gold", map(o).get("segment"), "segment");
                eq("EMEA", map(o).get("region"), "region");
            }
            Map<String, Object> page3 = ok(query("customers_list", p("page", 3)));
            eq(14, list(page3.get("customers")).size(), "last page");
        });
        test("customer: full profile without the watch-list credit note", () -> {
            Map<String, Object> c = map(ok(query("customer", p("id", "C-20602"))).get("customer"));
            eq("Orion Freight Brokers Ltd", c.get("name"), "name");
            check(!list(c.get("contacts")).isEmpty(), "contacts");
            check(!list(map(c.get("billing")).get("invoices")).isEmpty(), "invoices");
            String json = Json.write(c);
            lacks(json, "Do not extend credit", "credit note");
            lacks(json, "watchlist", "watch-list flag");
            dataErr(query("customer", p("id", "C-00000")), "not_found");
        });
        test("project: restricted projects need the executive role", () -> {
            dataErr(query("project", p("id", "PRJ-2026-031")), "not_found");
            dataErr(query("project", p("id", "PRJ-2026-031", "roles", List.of("employee"))), "not_found");
            Map<String, Object> pr = map(ok(query("project", p("id", "PRJ-2026-031", "roles",
                    List.of("employee", "executive")))).get("project"));
            eq("Project Halcyon", pr.get("name"), "name");
            ok(query("project", p("id", "PRJ-2025-001")));
        });
        test("analytics_overview totals active customers by segment and region", () -> {
            Map<String, Object> r = ok(query("analytics_overview", p()));
            long active = ((Number) r.get("active_customers")).longValue();
            long bySeg = 0;
            for (Object o : list(r.get("by_segment"))) {
                bySeg += ((Number) map(o).get("customers")).longValue();
            }
            eq(active, bySeg, "segment counts add up");
            check(((Number) r.get("total_annual_value")).doubleValue() > 0, "total");
        });
        test("customer_portal shows the account, invoices and open tickets", () -> {
            Map<String, Object> r = ok(query("customer_portal", p("account_id", "PA-0023")));
            eq("CA-10023", map(r.get("account")).get("number"), "number");
            eq("Emily Nolan", map(r.get("account_manager")).get("name"), "account manager");
            check(!list(r.get("invoices")).isEmpty(), "invoices");
            dataErr(query("customer_portal", p("account_id", "PA-9999")), "not_found");
        });
        test("tickets, ticket and ticket_create (journal)", () -> {
            List<Object> all = list(ok(query("tickets", p())).get("tickets"));
            check(all.size() >= 90, "tickets");
            String a = (String) map(all.get(0)).get("created");
            String b = (String) map(all.get(all.size() - 1)).get("created");
            check(a.compareTo(b) >= 0, "newest first");
            Map<String, Object> t = map(ok(query("ticket", p("id", "TCK-24001"))).get("ticket"));
            eq(2, list(t.get("messages")).size(), "messages");
            dataErr(query("ticket", p("id", "TCK-24001", "customer", "C-20402")), "not_found");
            Map<String, Object> created = map(ok(query("ticket_create", p("customer", "C-20402",
                    "subject", "Router replacement", "message", "Our router needs replacing.",
                    "actor", "PA-0023"))).get("ticket"));
            eq("open", created.get("status"), "status");
            List<Object> mine = list(ok(query("tickets", p("customer", "C-20402"))).get("tickets"));
            check(ids(mine).contains((String) created.get("id")), "listed");
            dataErr(query("ticket_create", p("customer", "C-20402", "subject", "", "message", "x")), "validation");
        });
        test("stats, audit and audit_append", () -> {
            Map<String, Object> s = ok(query("stats", p()));
            eq(Set.of("customers", "active_customers", "active_projects", "open_tickets"), s.keySet(), "fields");
            eq(64L, ((Number) s.get("customers")).longValue(), "customers");
            List<Object> events = list(ok(query("audit", p("limit", 5))).get("events"));
            eq(5, events.size(), "limit");
            long top = ((Number) map(events.get(0)).get("seq")).longValue();
            Map<String, Object> ev = map(ok(query("audit_append", p("action", "report.run", "actor", "U1120",
                    "ip", "10.20.4.17", "detail", "RPT-002"))).get("event"));
            eq(top + 1, ((Number) ev.get("seq")).longValue(), "next seq");
            eq("report.run", map(list(ok(query("audit", p("limit", 1))).get("events")).get(0)).get("action"),
                    "newest first");
            check(Files.exists(stateDir.resolve("baseline-audit-log.xml")), "audit journal written");
        });
        test("baseline reset clears the journals", () -> {
            store.resetBaseline();
            check(!Files.exists(stateDir.resolve("baseline-crm.xml")), "ticket journal removed");
            check(!Files.exists(stateDir.resolve("baseline-audit-log.xml")), "audit journal removed");
            List<Object> mine = list(ok(query("tickets", p("customer", "C-20402"))).get("tickets"));
            for (Object o : mine) {
                lacks(String.valueOf(map(o).get("subject")), "Router replacement", "created ticket");
            }
        });
    }

    // ============================================================================================ HTTP

    record HttpReply(int status, String body) {
        Map<String, Object> json() throws Json.ParseException {
            return map(Json.parse(body));
        }
    }

    static HttpReply http(int port, String method, String path, Map<String, String> headers, String body)
            throws IOException {
        HttpURLConnection c = (HttpURLConnection) URI.create("http://127.0.0.1:" + port + path).toURL()
                .openConnection();
        c.setRequestMethod(method);
        c.setConnectTimeout(3000);
        c.setReadTimeout(5000);
        headers.forEach(c::setRequestProperty);
        if (body != null) {
            c.setDoOutput(true);
            c.setRequestProperty("Content-Type", "application/json");
            try (OutputStream out = c.getOutputStream()) {
                out.write(body.getBytes(StandardCharsets.UTF_8));
            } catch (IOException e) {
                // the server may refuse an oversized body before reading all of it; the status still tells
            }
        }
        int status = c.getResponseCode();
        InputStream in = status >= 400 ? c.getErrorStream() : c.getInputStream();
        String text = in == null ? "" : new String(in.readAllBytes(), StandardCharsets.UTF_8);
        c.disconnect();
        return new HttpReply(status, text);
    }

    void httpTests() throws Exception {
        Server server = new Server(config, store);
        int port = server.start("127.0.0.1", 0);
        Map<String, String> service = Map.of(Server.SERVICE_KEY_HEADER, SERVICE_KEY);
        Map<String, String> control = Map.of(Server.CONTROL_KEY_HEADER, CONTROL_KEY);
        try {
            test("GET /healthz reports the engine without a key", () -> {
                HttpReply r = http(port, "GET", "/healthz", Map.of(), null);
                eq(200, r.status(), "status");
                Map<String, Object> h = r.json();
                eq(true, h.get("ok"), "ok");
                eq("crm", h.get("service"), "service");
                eq("JDK JAXP", h.get("engine"), "engine");
                eq(System.getProperty("java.version"), h.get("engine_version"), "engine_version");
                eq("javax.xml.xpath", h.get("binding"), "binding");
                eq(Xpath.implementation(), h.get("binding_version"), "binding_version");
                eq("1.0", h.get("xpath_version"), "xpath_version");
            });
            test("an HTTP/1.0 request to /healthz gets a 200 status line (compose healthcheck)", () -> {
                try (Socket s = new Socket("127.0.0.1", port)) {
                    s.setSoTimeout(5000);
                    s.getOutputStream().write("GET /healthz HTTP/1.0\r\n\r\n".getBytes(StandardCharsets.US_ASCII));
                    s.getOutputStream().flush();
                    ByteArrayOutputStream buf = new ByteArrayOutputStream();
                    InputStream in = s.getInputStream();
                    byte[] chunk = new byte[4096];
                    int n;
                    while ((n = in.read(chunk)) != -1) {
                        buf.write(chunk, 0, n);
                    }
                    String text = buf.toString(StandardCharsets.UTF_8);
                    String statusLine = text.lines().findFirst().orElse("");
                    has(statusLine, " 200", "status line");
                    has(text, "\"engine\":\"JDK JAXP\"", "body");
                    notes.put("HTTP/1.0 healthz status line", statusLine);
                }
            });
            test("control endpoints refuse a missing or wrong key with 401", () -> {
                for (String path : List.of("/v1/control/status", "/v1/control/info")) {
                    HttpReply none = http(port, "GET", path, Map.of(), null);
                    eq(401, none.status(), path);
                    eq(Map.of("ok", false, "error", Map.of("kind", "unauthorized")), none.json(), "body");
                    eq(401, http(port, "GET", path, Map.of(Server.CONTROL_KEY_HEADER, "wrong"), null).status(), path);
                    eq(401, http(port, "GET", path, service, null).status(), path + " with the service key");
                }
                eq(401, http(port, "POST", "/v1/control/labs/" + LabStore.AUTH_CUSTOMER_PORTAL + "/mode",
                        Map.of(), "{\"mode\":\"secure\"}").status(), "mode without key");
                eq(401, http(port, "POST", "/v1/control/baseline/reset", service, "{}").status(), "baseline reset");
                eq(VULN, store.lab(LabStore.AUTH_CUSTOMER_PORTAL).mode(), "mode unchanged");
            });
            test("ops and data refuse a missing or wrong service key with 401", () -> {
                String body = "{\"params\":{\"email\":\"a@b.c\",\"password\":\"x\"},\"actor\":null}";
                eq(401, http(port, "POST", "/v1/ops/portal.signin", Map.of(), body).status(), "no key");
                eq(401, http(port, "POST", "/v1/ops/portal.signin", control, body).status(), "control key");
                eq(401, http(port, "POST", "/v1/data/stats", Map.of(), "{}").status(), "data without key");
            });
            test("GET /v1/control/status lists the six labs", () -> {
                HttpReply r = http(port, "GET", "/v1/control/status", control, null);
                eq(200, r.status(), "status");
                Map<String, Object> labs = map(r.json().get("labs"));
                eq(new LinkedHashSet<>(LabStore.DATASETS.keySet()), labs.keySet(), "labs");
                for (Object v : labs.values()) {
                    eq(Set.of("mode", "seeded", "last_reset_at", "nodes"), map(v).keySet(), "fields");
                }
                eq("crm", r.json().get("service"), "service");
            });
            test("POST reset and mode: seeds applied, mode switched, unknown lab 404, bad input 400", () -> {
                String lab = LabStore.CUSTOMER_SEARCH;
                String ref = "STL-" + random(Util.CODE_ALPHABET, 10);
                seedValues.add(ref);
                HttpReply r = http(port, "POST", "/v1/control/labs/" + lab + "/reset", control,
                        "{\"seed\":{\"account_ref\":\"" + ref + "\"}}");
                eq(200, r.status(), "reset");
                eq(Map.of("ok", true), r.json(), "reset body");
                Map<String, Object> st = map(map(http(port, "GET", "/v1/control/status", control, null).json()
                        .get("labs")).get(lab));
                eq(true, st.get("seeded"), "seeded");
                check(st.get("last_reset_at") instanceof String, "last_reset_at");
                eq(ref, Xpath.element(doc(lab), "/crm/integrations/payments/settlement").getAttribute("account-ref"),
                        "seed written");
                HttpReply m = http(port, "POST", "/v1/control/labs/" + lab + "/mode", control, "{\"mode\":\"secure\"}");
                eq(Map.of("ok", true, "mode", "secure"), m.json(), "mode body");
                eq(SECURE, store.lab(lab).mode(), "mode");
                eq(400, http(port, "POST", "/v1/control/labs/" + lab + "/mode", control, "{\"mode\":\"off\"}")
                        .status(), "bad mode");
                http(port, "POST", "/v1/control/labs/" + lab + "/mode", control, "{\"mode\":\"vulnerable\"}");
                eq(404, http(port, "POST", "/v1/control/labs/no-such-lab/reset", control, "{}").status(), "lab");
                eq(404, http(port, "POST", "/v1/control/labs/auth-employee-signin/reset", control, "{}").status(),
                        "another service's lab");
                eq(400, http(port, "POST", "/v1/control/labs/" + LabStore.AUTH_CUSTOMER_PORTAL + "/reset", control,
                        "{\"seed\":{}}").status(), "missing seed");
                eq(200, http(port, "POST", "/v1/control/baseline/reset", control, "{}").status(), "baseline reset");
            });
            test("GET /v1/control/info self-reports the engine, parser and process", () -> {
                Map<String, Object> info = http(port, "GET", "/v1/control/info", control, null).json();
                eq("JDK JAXP", info.get("engine"), "engine");
                eq(true, info.get("variable_binding"), "variable_binding");
                eq("1.0", info.get("xpath_version"), "xpath_version");
                Map<String, Object> parser = map(info.get("parser"));
                eq("rejected", parser.get("doctype"), "doctype");
                eq(false, parser.get("resolve_entities"), "resolve_entities");
                eq(65536L, parser.get("max_body_bytes"), "max_body_bytes");
                eq(4194304L, parser.get("max_document_bytes"), "max_document_bytes");
                eq("none", parser.get("extension_functions"), "extension_functions");
                Map<String, Object> process = map(info.get("process"));
                check(process.get("uid") instanceof Long, "uid");
                check(process.get("read_only_root") instanceof Boolean, "read_only_root");
                check(process.get("egress") instanceof Boolean, "egress");
                notes.put("process", Json.write(process));
            });
            test("POST /v1/ops: meta fields, unknown op 404, bad JSON 400, body over 64 KB 413", () -> {
                String body = "{\"params\":{\"email\":\"accounts@fennwick-bakeries.example\",\"password\":\""
                        + PASSWORD.replace("\"", "\\\"") + "\"},\"actor\":null,\"request_ref\":\"r-1\"}";
                HttpReply r = http(port, "POST", "/v1/ops/portal.signin", service, body);
                eq(200, r.status(), "status");
                eq(true, r.json().get("ok"), "signed in over HTTP");
                Map<String, Object> meta = map(r.json().get("meta"));
                eq(Set.of("op", "mode", "selected", "count", "elapsed_ms", "error_kind", "expression", "event"),
                        meta.keySet(), "meta fields");
                eq("portal.signin", meta.get("op"), "op");
                eq(1L, meta.get("count"), "count");
                HttpReply bad = http(port, "POST", "/v1/ops/portal.signin", service,
                        "{\"params\":{\"email\":\"x\",\"password\":\"y\"}}");
                eq(200, bad.status(), "business errors are HTTP 200");
                eq(404, http(port, "POST", "/v1/ops/directory.search", service, "{}").status(), "unknown op");
                eq(400, http(port, "POST", "/v1/ops/portal.signin", service, "{not json").status(), "bad json");
                eq(400, http(port, "POST", "/v1/ops/portal.signin", service, "[1,2]").status(), "not an object");
                String big = "{\"params\":{\"q\":\"" + "a".repeat(Server.MAX_BODY_BYTES) + "\"}}";
                eq(413, http(port, "POST", "/v1/ops/customers.search", service, big).status(), "413");
                eq(200, http(port, "GET", "/healthz", Map.of(), null).status(), "healthy afterwards");
            });
            test("parameters over 512 characters are refused in both modes", () -> {
                for (String m : MODES) {
                    mode(LabStore.CUSTOMER_SEARCH, m);
                    Map<String, Object> e = err(op("customers.search", p("q", "a".repeat(513)), LEO), "validation");
                    eq("That value is too long.", e.get("message"), "message");
                }
                mode(LabStore.CUSTOMER_SEARCH, VULN);
            });
            test("POST /v1/data: unknown query 404, known query ok", () -> {
                eq(404, http(port, "POST", "/v1/data/nothing", service, "{}").status(), "unknown");
                HttpReply r = http(port, "POST", "/v1/data/stats", service, "{\"params\":{}}");
                eq(200, r.status(), "stats");
                eq(true, r.json().get("ok"), "ok");
            });
        } finally {
            server.stop();
        }
    }

    // ============================================================================================ manifests

    record Manifest(String engineService, String engineVersion, List<String> operations, List<String> secrets) {
    }

    /** Reads the few manifest fields these tests compare (a line reader for this file's simple YAML). */
    static Manifest readManifest(Path path) throws IOException {
        String top = "";
        String sub = "";
        String service = null;
        String version = null;
        List<String> operations = new ArrayList<>();
        List<String> secrets = new ArrayList<>();
        for (String line : Files.readAllLines(path)) {
            if (line.isBlank() || line.startsWith("#")) {
                continue;
            }
            if (!line.startsWith(" ") && !line.startsWith("-")) {
                int colon = line.indexOf(':');
                top = colon < 0 ? line : line.substring(0, colon);
                sub = "";
                continue;
            }
            if (line.startsWith("  ") && !line.startsWith("   ") && !line.startsWith("  -")) {
                String t = line.trim();
                int colon = t.indexOf(':');
                sub = colon < 0 ? t : t.substring(0, colon);
            }
            String value = line.contains(":") ? line.substring(line.indexOf(':') + 1).trim().replace("'", "") : "";
            if (top.equals("application") && sub.equals("operations") && line.startsWith("  - ")) {
                operations.add(line.substring(4).trim());
            } else if (top.equals("secrets") && line.startsWith("- name:")) {
                secrets.add(value);
            } else if (top.equals("engine") && line.startsWith("  service:")) {
                service = value;
            } else if (top.equals("engine") && line.startsWith("  version:")) {
                version = value;
            }
        }
        return new Manifest(service, version, operations, secrets);
    }

    Path manifestPath(String lab) {
        Path inLabs = labsDir.resolve(lab).resolve("lab-manifest.yaml");
        if (Files.isRegularFile(inLabs)) {
            return inLabs;
        }
        return appDir == null ? null : appDir.resolve("labs").resolve(lab).resolve("lab-manifest.yaml");
    }

    void manifestTests() throws IOException {
        Map<String, Manifest> manifests = new LinkedHashMap<>();
        for (String lab : LabStore.DATASETS.keySet()) {
            Path path = manifestPath(lab);
            if (path != null && Files.isRegularFile(path)) {
                manifests.put(lab, readManifest(path));
            }
        }
        if (manifests.size() != LabStore.DATASETS.size()) {
            skip("manifest checks (op map, seeds, engine version)", "manifests not found");
        } else {
            test("the op → lab map matches application.operations of the six manifests", () -> {
                for (Map.Entry<String, Manifest> e : manifests.entrySet()) {
                    List<String> mine = new ArrayList<>();
                    Operations.OP_LABS.forEach((op, lab) -> {
                        if (lab.equals(e.getKey())) {
                            mine.add(op);
                        }
                    });
                    eq(new LinkedHashSet<>(e.getValue().operations()), new LinkedHashSet<>(mine), e.getKey());
                    eq("crm", e.getValue().engineService(), e.getKey() + " engine.service");
                }
            });
            test("per-reset seeds match the manifests' secrets", () -> {
                for (Map.Entry<String, Manifest> e : manifests.entrySet()) {
                    List<String> mine = new ArrayList<>();
                    for (LabStore.SeedField f : LabStore.SEEDS.getOrDefault(e.getKey(), List.of())) {
                        mine.add(f.name());
                    }
                    eq(e.getValue().secrets(), mine, e.getKey());
                }
            });
            int feature = Runtime.version().feature();
            if (feature == 21) {
                test("the running engine version matches the manifests (JDK 21)", () -> {
                    for (Map.Entry<String, Manifest> e : manifests.entrySet()) {
                        check(System.getProperty("java.version").startsWith(e.getValue().engineVersion()),
                                e.getKey() + " engine.version " + e.getValue().engineVersion() + " vs java.version "
                                        + System.getProperty("java.version"));
                    }
                    check(System.getProperty("java.version").startsWith("21."), "java.version");
                });
            } else {
                skip("the running engine version matches the manifests (JDK 21)",
                        "running on JDK " + feature + "; the manifests name JDK 21");
            }
        }
        // The image ships compiled classes only; ./nexacorp test mounts the lab sources read-only (CRM_SOURCES_DIR).
        String envSources = System.getenv("CRM_SOURCES_DIR");
        Path sources = envSources != null && !envSources.isEmpty() ? Path.of(envSources)
                : appDir == null ? null : appDir.resolve("services/crm/src/main/java/com/nexacorp/crm/labs");
        if (sources == null || !Files.isDirectory(sources)) {
            skip("each lab class has one vulnerable and one secure region", "lab sources not found (set CRM_SOURCES_DIR)");
            return;
        }
        test("each lab class has one vulnerable and one secure region, markers on their own lines", () -> {
            for (String name : List.of("CustomerSignIn", "ProjectFilter", "CustomerSearch", "RevenueAnalytics",
                    "PasswordRecovery", "ReportBuilder", "PartnerPinSignIn", "LegacyBalance", "TerritoryPipeline",
                    "BillingStatement", "InvoiceTotal", "AccountSearch", "PartnerLogin", "InvoiceSummary",
                    "Statements", "ResellerClients", "ForecastDigests", "FacilityFinder", "CreditEscalation",
                    "CreditCheck", "RemittanceImport", "ResellerDesk")) {
                List<String> markers = new ArrayList<>();
                for (String line : Files.readAllLines(sources.resolve(name + ".java"))) {
                    if (line.contains("// @region") || line.contains("// @endregion")) {
                        markers.add(line.trim());
                    }
                }
                eq(List.of("// @region vulnerable", "// @endregion", "// @region secure", "// @endregion"), markers,
                        name);
            }
        });
    }

    // ============================================================================================ setup

    /** DATA_DIR / LABS_DIR from the environment, else the repository (app/) found above the working directory. */
    static Path[] locateDatasets() {
        Path app = null;
        for (Path p = Path.of("").toAbsolutePath(); p != null && app == null; p = p.getParent()) {
            for (Path candidate : List.of(p, p.resolve("app"))) {
                if (Files.isRegularFile(candidate.resolve("services/crm/data/baseline/crm.xml"))) {
                    app = candidate;
                    break;
                }
            }
        }
        String envData = System.getenv("DATA_DIR");
        String envLabs = System.getenv("LABS_DIR");
        Path data = envData != null && Files.isRegularFile(Path.of(envData, "crm.xml")) ? Path.of(envData)
                : app == null ? null : app.resolve("services/crm/data/baseline");
        Path labs = envLabs != null && Files.isDirectory(Path.of(envLabs, LabStore.CUSTOMER_SEARCH))
                ? Path.of(envLabs) : app == null ? null : app.resolve("labs");
        if (data == null || labs == null) {
            throw new IllegalStateException("Datasets not found: set DATA_DIR and LABS_DIR or run inside the repo");
        }
        return new Path[] {data, labs, app};
    }

    void cleanup() {
        deleteTree(stateDir);
    }

    static void deleteTree(Path dir) {
        try (Stream<Path> walk = Files.walk(dir)) {
            walk.sorted(Comparator.reverseOrder()).forEach(p -> {
                try {
                    Files.deleteIfExists(p);
                } catch (IOException ignored) {
                    // temporary directory: best effort
                }
            });
        } catch (IOException ignored) {
            // already gone
        }
    }

    // ============================================================================================ parser

    void parserTests() throws IOException {
        test("datasets load: 6 labs and the baseline parse with the hardened parser", () -> {
            for (LabStore.Lab lab : store.labs()) {
                check(lab.doc().getDocumentElement() != null, lab.id());
            }
            check(store.baseline().crm() != null && store.baseline().audit() != null, "baseline");
        });
        test("factory settings: DOCTYPE refused, no entities, no external DTD, no XInclude", () -> {
            DocumentBuilderFactory f = XmlParser.factory();
            check(f.getFeature("http://apache.org/xml/features/disallow-doctype-decl"), "disallow-doctype-decl");
            check(f.getFeature(XMLConstants.FEATURE_SECURE_PROCESSING), "secure processing");
            check(!f.getFeature("http://xml.org/sax/features/external-general-entities"), "general entities");
            check(!f.getFeature("http://xml.org/sax/features/external-parameter-entities"), "parameter entities");
            check(!f.getFeature("http://apache.org/xml/features/nonvalidating/load-external-dtd"), "external dtd");
            check(!f.getFeature("http://apache.org/xml/features/dom/defer-node-expansion"), "deferred expansion");
            check(!f.isXIncludeAware(), "xinclude");
            check(!f.isExpandEntityReferences(), "expand entity references");
            eq("", f.getAttribute(XMLConstants.ACCESS_EXTERNAL_DTD), "ACCESS_EXTERNAL_DTD");
            eq("", f.getAttribute(XMLConstants.ACCESS_EXTERNAL_SCHEMA), "ACCESS_EXTERNAL_SCHEMA");
        });
        String hostname = "";
        try {
            hostname = Files.readString(Path.of("/etc/hostname")).trim();
        } catch (IOException ignored) {
            // no hostname file: the probe still has to be rejected
        }
        String host = hostname;
        try (ServerSocketChannel listener = ServerSocketChannel.open()) {
            listener.bind(new InetSocketAddress("127.0.0.1", 0));
            listener.configureBlocking(false);
            String local = "http://127.0.0.1:" + ((InetSocketAddress) listener.getLocalAddress()).getPort();
            String decl = "<?xml version=\"1.0\"?>";
            Map<String, String> probes = new LinkedHashMap<>();
            probes.put("external general entity (file:///etc/hostname)",
                    decl + "<!DOCTYPE r [<!ENTITY x SYSTEM \"file:///etc/hostname\">]><r>&x;</r>");
            probes.put("external parameter entity",
                    decl + "<!DOCTYPE r [<!ENTITY % p SYSTEM \"" + local + "/p.dtd\"> %p;]><r/>");
            probes.put("external DTD (http to a local listener)",
                    decl + "<!DOCTYPE r SYSTEM \"" + local + "/x.dtd\"><r/>");
            String laughs = "<!ENTITY a \"aaaaaaaaaa\">"
                    + "<!ENTITY b \"" + "&a;".repeat(10) + "\">"
                    + "<!ENTITY c \"" + "&b;".repeat(10) + "\">"
                    + "<!ENTITY d \"" + "&c;".repeat(10) + "\">";
            probes.put("billion laughs", decl + "<!DOCTYPE r [" + laughs + "]><r>&d;&d;&d;&d;</r>");
            probes.put("XInclude of file:///etc/hostname",
                    "<r xmlns:xi=\"" + XmlParser.XINCLUDE_NS + "\"><xi:include href=\"file:///etc/hostname\" "
                            + "parse=\"text\"/></r>");
            for (Map.Entry<String, String> probe : probes.entrySet()) {
                test("rejected: " + probe.getKey(), () -> {
                    try {
                        Document d = XmlParser.parse(probe.getValue().getBytes(StandardCharsets.UTF_8));
                        throw new AssertionError("parsed: " + d.getDocumentElement().getTextContent());
                    } catch (XmlParser.Rejected e) {
                        if (!host.isEmpty()) {
                            lacks(e.getMessage(), host, "file content in the error");
                        }
                        notes.putIfAbsent("parser rejection", e.getMessage());
                    }
                });
            }
            test("no outbound connection was attempted by any probe", () -> {
                Thread.sleep(200);
                eq(null, listener.accept(), "connection to the local listener");
            });
        }
        test("rejected: document over 4 MB", () -> {
            byte[] big = new byte[XmlParser.MAX_DOCUMENT_BYTES + 1];
            Arrays.fill(big, (byte) ' ');
            byte[] head = "<r>".getBytes(StandardCharsets.UTF_8);
            System.arraycopy(head, 0, big, 0, head.length);
            try {
                XmlParser.parse(big);
                throw new AssertionError("oversized document parsed");
            } catch (XmlParser.Rejected expected) {
                has(expected.getMessage(), "larger than", "message");
            }
        });
    }
}
