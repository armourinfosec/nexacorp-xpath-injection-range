package com.nexacorp.crm;

import java.io.IOException;
import java.nio.file.AtomicMoveNotSupportedException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.time.Duration;
import java.util.ArrayDeque;
import java.util.Collections;
import java.util.Deque;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.locks.ReentrantLock;
import org.w3c.dom.Document;
import org.w3c.dom.Element;
import org.w3c.dom.NamedNodeMap;
import org.w3c.dom.Node;

/**
 * One in-memory DOM per lab plus the baseline documents. DOM and XPath objects are not thread-safe, so every
 * operation on a lab runs while holding that lab's lock. Mutable state is written to STATE_DIR as an XML snapshot
 * (temp file + atomic move) in which every per-reset value is blanked.
 */
public final class LabStore {
    public static final String AUTH_CUSTOMER_PORTAL = "auth-customer-portal";
    public static final String PROJECT_YEAR_FILTER = "basic-project-year-filter";
    public static final String CUSTOMER_SEARCH = "extract-customer-search-union";
    public static final String REVENUE_ANALYTICS = "error-revenue-analytics";
    public static final String PASSWORD_RECOVERY = "error-password-recovery";
    public static final String REPORT_BUILDER = "second-order-report-builder";
    // API labs (PLAN §13)
    public static final String REST_PARTNER_PIN = "rest-partner-pin-types";
    public static final String REST_LEGACY_BALANCE = "rest-legacy-v1-balance";
    public static final String REST_TERRITORY = "rest-territory-method-override";
    public static final String SOAP_BILLING = "soap-billing-usernametoken";
    public static final String SOAP_FAULT_DETAIL = "soap-accounts-fault-detail";
    public static final String SOAP_NAMESPACE_GUARD = "soap-accounts-namespace-guard";
    public static final String GQL_PARTNER_LOGIN = "graphql-partner-login-mutation";
    public static final String GQL_PARTNER_SUGGESTIONS = "graphql-partner-suggestions";
    // Very Hard and Insane labs (PLAN §14)
    public static final String REST_VH_STATEMENTS = "rest-vh-statements-media-type";
    public static final String REST_INS_RESELLER = "rest-ins-reseller-client-credentials";
    public static final String REST_INS_DIGESTS = "rest-ins-digest-forecast";
    public static final String SOAP_VH_FACILITY = "soap-vh-facility-finder-limits";
    public static final String SOAP_INS_CREDIT = "soap-ins-credit-escalation";
    public static final String GQL_VH_CREDIT = "graphql-vh-credit-check-batching";
    public static final String GQL_VH_REMITTANCE = "graphql-vh-remittance-import";
    public static final String GQL_INS_RESELLER = "graphql-ins-reseller-impersonation";

    /** Lab id → dataset file in LABS_DIR/<lab>/data/. */
    public static final Map<String, String> DATASETS;

    static {
        Map<String, String> m = new LinkedHashMap<>();
        m.put(AUTH_CUSTOMER_PORTAL, "crm-portal.xml");
        m.put(PROJECT_YEAR_FILTER, "crm-portfolio.xml");
        m.put(CUSTOMER_SEARCH, "crm.xml");
        m.put(REVENUE_ANALYTICS, "crm.xml");
        m.put(PASSWORD_RECOVERY, "crm-portal.xml");
        m.put(REPORT_BUILDER, "crm.xml");
        m.put(REST_PARTNER_PIN, "crm-portal.xml");
        m.put(REST_LEGACY_BALANCE, "crm.xml");
        m.put(REST_TERRITORY, "crm.xml");
        m.put(SOAP_BILLING, "crm.xml");
        m.put(SOAP_FAULT_DETAIL, "crm.xml");
        m.put(SOAP_NAMESPACE_GUARD, "crm.xml");
        m.put(GQL_PARTNER_LOGIN, "crm-portal.xml");
        m.put(GQL_PARTNER_SUGGESTIONS, "crm.xml");
        m.put(REST_VH_STATEMENTS, "crm.xml");
        m.put(REST_INS_RESELLER, "crm.xml");
        m.put(REST_INS_DIGESTS, "crm.xml");
        m.put(SOAP_VH_FACILITY, "crm.xml");
        m.put(SOAP_INS_CREDIT, "crm.xml");
        m.put(GQL_VH_CREDIT, "crm.xml");
        m.put(GQL_VH_REMITTANCE, "crm.xml");
        m.put(GQL_INS_RESELLER, "crm.xml");
        DATASETS = Collections.unmodifiableMap(m);
    }

    /** A per-reset value: written by reset through DOM calls, blanked in every snapshot. */
    record SeedField(String name, String path, String attribute, boolean sha256) {
    }

    static final Map<String, List<SeedField>> SEEDS = Map.ofEntries(
            Map.entry(AUTH_CUSTOMER_PORTAL, List.of(new SeedField("password",
                    "/crm/portal-accounts/account[@id='PA-0442']/password-hash", null, true))),
            Map.entry(CUSTOMER_SEARCH, List.of(new SeedField("account_ref",
                    "/crm/integrations/payments/settlement", "account-ref", false))),
            Map.entry(REVENUE_ANALYTICS, List.of(new SeedField("facility_reference",
                    "/crm/finance/treasury/facility", "reference", false))),
            Map.entry(PASSWORD_RECOVERY, List.of(new SeedField("recovery_code",
                    "/crm/portal-accounts/account[@id='PA-0587']/recovery", "code", false))),
            Map.entry(REST_PARTNER_PIN, List.of(new SeedField("pin",
                    "/crm/portal-accounts/account[@id='PA-0469']/api-access", "pin", false))),
            Map.entry(REST_LEGACY_BALANCE, List.of(new SeedField("settlement_ref",
                    "/crm/integrations/payments/settlement", "account-ref", false))),
            Map.entry(SOAP_BILLING, List.of(new SeedField("password",
                    "/crm/integrations/service-accounts/account[@id='SVC-07']/password-hash", null, true))),
            Map.entry(SOAP_FAULT_DETAIL, List.of(new SeedField("facility_reference",
                    "/crm/finance/treasury/facility", "reference", false))),
            Map.entry(SOAP_NAMESPACE_GUARD, List.of(new SeedField("release_key",
                    "/crm/finance/escrow/instruction[@id='ESC-2026-014']", "release-key", false))),
            Map.entry(GQL_PARTNER_LOGIN, List.of(new SeedField("pin",
                    "/crm/portal-accounts/account[@id='PA-0491']/api-access", "pin", false))),
            Map.entry(GQL_PARTNER_SUGGESTIONS, List.of(new SeedField("policy_number",
                    "/crm/finance/insurance/policy[@cover='trade-credit']", "number", false))),
            Map.entry(REST_VH_STATEMENTS, List.of(new SeedField("factoring_reference",
                    "/crm/finance/factoring/agreement[@id='FA-2026-03']", "reference", false))),
            Map.entry(REST_INS_RESELLER, List.of(new SeedField("escrow_release_key",
                    "/crm/finance/escrow/agreement[@id='ESC-RSL-0712']", "release-key", false))),
            Map.entry(REST_INS_DIGESTS, List.of(
                    new SeedField("forecast_code", "/crm/finance/forecasts/forecast[@id='FY2027']", "unlock-code",
                            false),
                    new SeedField("forecast_reference", "/crm/finance/forecasts/forecast[@id='FY2027']/board-pack",
                            "reference", false))),
            Map.entry(SOAP_VH_FACILITY, List.of(new SeedField("release_code",
                    "/crm/finance/facilities/facility[@id='TLB-2026-02']/drawdown", "release-code", false))),
            Map.entry(SOAP_INS_CREDIT, List.of(new SeedField("writeoff_authorisation",
                    "/crm/credit-control/writeoffs/authorisation[@case='CC-2026-0419']", "code", false))),
            Map.entry(GQL_VH_CREDIT, List.of(new SeedField("claim_code",
                    "/crm/customers/customer[@id='C-20402']/billing/credit-notes/note[@id='CN-2026-0417']",
                    "claim-code", false))),
            Map.entry(GQL_INS_RESELLER, List.of(new SeedField("rebate_key",
                    "/crm/channel/reseller[@id='RSL-07']/rebates/statement[@quarter='2026-Q4']", "key", false))));

    static final String PUBLISHED_HASHES = "/crm/portal-accounts/account[@published='true']/password-hash";
    /** The published partner integration of the PartnerBilling SOAP service (SOAP-02) signs in the same way. */
    static final String PUBLISHED_SERVICE_HASHES =
            "/crm/integrations/service-accounts/account[@published='true']/password-hash";
    static final int RECOVERY_ATTEMPTS = 10;
    static final long RECOVERY_WINDOW_MILLIS = Duration.ofMinutes(5).toMillis();

    public static final class Lab {
        private final String id;
        private final String dataset;
        private final ReentrantLock lock = new ReentrantLock();
        private final RateLimiter limiter = new RateLimiter(RECOVERY_ATTEMPTS, RECOVERY_WINDOW_MILLIS);
        private final Map<String, String> runExpressions = new ConcurrentHashMap<>();
        private Document doc;
        private volatile String mode;
        private volatile boolean seeded;
        private volatile String lastResetAt;
        private volatile Map<String, String> seeds = Map.of();

        Lab(String id, String dataset, String mode) {
            this.id = id;
            this.dataset = dataset;
            this.mode = mode;
        }

        public String id() {
            return id;
        }

        public Document doc() {
            return doc;
        }

        public String mode() {
            return mode;
        }

        public boolean seeded() {
            return seeded;
        }

        public ReentrantLock lock() {
            return lock;
        }

        public RateLimiter limiter() {
            return limiter;
        }

        /** The expression a scheduler run evaluated, kept in memory for the query log. */
        public void noteRunExpression(String runId, String expression) {
            if (expression != null) {
                runExpressions.put(runId, expression);
            }
        }

        public String runExpression(String runId) {
            return runExpressions.get(runId);
        }

        Map<String, String> seeds() {
            return seeds;
        }
    }

    public static final class Baseline {
        private final ReentrantLock lock = new ReentrantLock();
        private Document crm;
        private Document audit;

        public ReentrantLock lock() {
            return lock;
        }

        public Document crm() {
            return crm;
        }

        public Document audit() {
            return audit;
        }
    }

    private final Config config;
    private final Map<String, Lab> labs = new LinkedHashMap<>();
    private final Baseline baseline = new Baseline();

    public LabStore(Config config) throws IOException {
        this.config = config;
        for (Map.Entry<String, String> e : DATASETS.entrySet()) {
            Lab lab = new Lab(e.getKey(), e.getValue(), config.defaultMode());
            lab.doc = loadStartup(snapshotPath(lab.id), pristinePath(lab));
            applyPublished(lab.doc);
            labs.put(lab.id, lab);
        }
        loadBaseline(true);
    }

    public Config config() {
        return config;
    }

    public Lab lab(String id) {
        return labs.get(id);
    }

    public List<Lab> labs() {
        return List.copyOf(labs.values());
    }

    public Baseline baseline() {
        return baseline;
    }

    Path pristinePath(Lab lab) {
        return config.labsDir().resolve(lab.id).resolve("data").resolve(lab.dataset);
    }

    Path snapshotPath(String name) {
        return config.stateDir().resolve(name + ".xml");
    }

    private Document loadStartup(Path snapshot, Path pristine) throws IOException {
        if (Files.isRegularFile(snapshot)) {
            try {
                Document doc = XmlParser.parse(snapshot);
                Log.info("loaded snapshot " + snapshot.getFileName());
                return doc;
            } catch (IOException e) {
                Log.warn("snapshot " + snapshot.getFileName() + " ignored: " + e.getMessage());
                deleteQuietly(snapshot);
            }
        }
        return XmlParser.parse(pristine);
    }

    // ------------------------------------------------------------------------------------------ control

    public void setMode(String labId, String mode) {
        Lab lab = labs.get(labId);
        lab.mode = mode;
        Log.info("lab " + labId + " mode " + mode);
    }

    /** Checks the seed for a lab; returns an error message or null. */
    public String checkSeed(String labId, Map<String, String> seed) {
        for (SeedField f : SEEDS.getOrDefault(labId, List.of())) {
            String v = seed.get(f.name());
            if (v == null || v.isEmpty()) {
                return "Missing seed value: " + f.name();
            }
            if (v.length() > 512) {
                return "Seed value too long: " + f.name();
            }
        }
        return null;
    }

    /** Drops the journal, reloads the pristine dataset, applies the seed, clears rate limits, keeps the mode. */
    public void reset(String labId, Map<String, String> seed) throws IOException {
        reset(labId, seed, false);
    }

    /**
     * With keepState (the validator reseeding a restarted service with the values it already holds) the snapshot of
     * learner changes is kept and only the per-reset values are written again.
     */
    public void reset(String labId, Map<String, String> seed, boolean keepState) throws IOException {
        Lab lab = labs.get(labId);
        String problem = checkSeed(labId, seed);
        if (problem != null) {
            throw new IllegalArgumentException(problem);
        }
        lab.lock.lock();
        try {
            Document doc = null;
            if (keepState && java.nio.file.Files.isRegularFile(snapshotPath(lab.id))) {
                try {
                    doc = XmlParser.parse(snapshotPath(lab.id));
                } catch (Exception e) {
                    Log.info("ignoring the snapshot of " + labId + ": " + e.getMessage());
                }
            }
            if (!keepState) {
                deleteQuietly(snapshotPath(lab.id));
            }
            if (doc == null) {
                doc = XmlParser.parse(pristinePath(lab));
            }
            applyPublished(doc);
            Map<String, String> applied = new LinkedHashMap<>();
            for (SeedField f : SEEDS.getOrDefault(labId, List.of())) {
                String value = seed.get(f.name());
                write(doc, f, f.sha256() ? Util.sha256Hex(value) : value);
                applied.put(f.name(), value);
            }
            if (PASSWORD_RECOVERY.equals(labId)) {
                Element recovery = Xpath.element(doc, SEEDS.get(labId).get(0).path());
                recovery.setAttribute("requested", Util.now());
                recovery.setAttribute("expires", Util.nowPlus(Duration.ofDays(7)));
            }
            lab.doc = doc;
            lab.seeds = Map.copyOf(applied);
            lab.seeded = true;
            if (!keepState) {
                lab.lastResetAt = Util.now();
                lab.limiter.clear();
                lab.runExpressions.clear();
            }
        } finally {
            lab.lock.unlock();
        }
        Log.info("lab " + labId + (keepState ? " reseeded" : " reset"));
    }

    public Map<String, Object> status() {
        Map<String, Object> out = new LinkedHashMap<>();
        for (Lab lab : labs.values()) {
            Map<String, Object> s = new LinkedHashMap<>();
            s.put("mode", lab.mode);
            s.put("seeded", lab.seeded);
            s.put("last_reset_at", lab.lastResetAt);
            lab.lock.lock();
            try {
                s.put("nodes", countNodes(lab.doc));
            } finally {
                lab.lock.unlock();
            }
            out.put(lab.id, s);
        }
        return out;
    }

    private static int countNodes(Document doc) {
        int count = 0;
        Deque<Node> stack = new ArrayDeque<>();
        stack.push(doc.getDocumentElement());
        while (!stack.isEmpty()) {
            Node n = stack.pop();
            if (n.getNodeType() == Node.TEXT_NODE && n.getNodeValue().isBlank()) {
                continue;
            }
            count++;
            NamedNodeMap attrs = n.getAttributes();
            if (attrs != null) {
                count += attrs.getLength();
            }
            for (Node c = n.getFirstChild(); c != null; c = c.getNextSibling()) {
                stack.push(c);
            }
        }
        return count;
    }

    // ------------------------------------------------------------------------------------------ seeds

    /** The published customer account (CA-10023) signs in with LAB_ACCOUNT_PASSWORD, and so does the published
     * partner integration account of PartnerBilling (accounts@fennwick-bakeries.example). */
    private void applyPublished(Document doc) {
        String hash = Util.sha256Hex(config.labAccountPassword());
        for (Element e : Xpath.elements(doc, PUBLISHED_HASHES)) {
            e.setTextContent(hash);
        }
        for (Element e : Xpath.elements(doc, PUBLISHED_SERVICE_HASHES)) {
            e.setTextContent(hash);
        }
    }

    private static void write(Document doc, SeedField f, String value) {
        Element target = Xpath.element(doc, f.path());
        if (target == null) {
            throw new IllegalStateException("Seed target missing: " + f.path());
        }
        if (f.attribute() == null) {
            target.setTextContent(value);
        } else {
            target.setAttribute(f.attribute(), value);
        }
    }

    private static void blank(String labId, Document copy) {
        for (Element e : Xpath.elements(copy, PUBLISHED_HASHES)) {
            e.setTextContent("");
        }
        for (Element e : Xpath.elements(copy, PUBLISHED_SERVICE_HASHES)) {
            e.setTextContent("");
        }
        for (SeedField f : SEEDS.getOrDefault(labId, List.of())) {
            if (Xpath.element(copy, f.path()) != null) {
                write(copy, f, "");
            }
        }
    }

    // ------------------------------------------------------------------------------------------ snapshots

    /** Persists a lab's mutable state. Call while holding the lab's lock. */
    public void snapshot(Lab lab) {
        Document copy = (Document) lab.doc.cloneNode(true);
        blank(lab.id, copy);
        writeSnapshot(snapshotPath(lab.id), copy);
    }

    /** Persists the baseline journals (tickets, audit). Call while holding the baseline lock. */
    public void snapshotBaseline() {
        Document crm = (Document) baseline.crm.cloneNode(true);
        blank("baseline", crm);
        writeSnapshot(snapshotPath("baseline-crm"), crm);
        writeSnapshot(snapshotPath("baseline-audit-log"), baseline.audit);
    }

    public void resetBaseline() throws IOException {
        baseline.lock.lock();
        try {
            deleteQuietly(snapshotPath("baseline-crm"));
            deleteQuietly(snapshotPath("baseline-audit-log"));
            loadBaseline(false);
        } finally {
            baseline.lock.unlock();
        }
        Log.info("baseline journals cleared");
    }

    private void loadBaseline(boolean startup) throws IOException {
        Path crm = config.dataDir().resolve("crm.xml");
        Path audit = config.dataDir().resolve("audit-log.xml");
        Document crmDoc = startup ? loadStartup(snapshotPath("baseline-crm"), crm) : XmlParser.parse(crm);
        Document auditDoc = startup ? loadStartup(snapshotPath("baseline-audit-log"), audit) : XmlParser.parse(audit);
        applyPublished(crmDoc);
        baseline.crm = crmDoc;
        baseline.audit = auditDoc;
    }

    private void writeSnapshot(Path target, Document doc) {
        Path tmp = null;
        try {
            byte[] bytes = XmlParser.serialize(doc);
            if (bytes.length > XmlParser.MAX_DOCUMENT_BYTES) {
                Log.warn("snapshot " + target.getFileName() + " not written: over the document size limit");
                return;
            }
            Files.createDirectories(target.getParent());
            tmp = Files.createTempFile(target.getParent(), "." + target.getFileName(), ".tmp");
            Files.write(tmp, bytes);
            try {
                Files.move(tmp, target, StandardCopyOption.ATOMIC_MOVE, StandardCopyOption.REPLACE_EXISTING);
            } catch (AtomicMoveNotSupportedException e) {
                Files.move(tmp, target, StandardCopyOption.REPLACE_EXISTING);
            }
            tmp = null;
        } catch (IOException e) {
            Log.warn("snapshot " + target.getFileName() + " not written: " + e.getMessage());
        } finally {
            if (tmp != null) {
                deleteQuietly(tmp);
            }
        }
    }

    private static void deleteQuietly(Path p) {
        try {
            Files.deleteIfExists(p);
        } catch (IOException e) {
            Log.warn("could not delete " + p.getFileName() + ": " + e.getMessage());
        }
    }
}
