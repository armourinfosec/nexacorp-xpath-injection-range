package com.nexacorp.crm.labs;

import com.nexacorp.crm.Call;
import com.nexacorp.crm.OpError;
import com.nexacorp.crm.Util;
import com.nexacorp.crm.Xpath;
import java.math.BigDecimal;
import java.nio.charset.StandardCharsets;
import java.security.GeneralSecurityException;
import java.security.SecureRandom;
import java.time.Duration;
import java.time.Instant;
import java.util.ArrayList;
import java.util.Base64;
import java.util.HexFormat;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import javax.crypto.Mac;
import javax.crypto.spec.SecretKeySpec;
import javax.xml.xpath.XPathConstants;
import javax.xml.xpath.XPathExpressionException;
import org.w3c.dom.Element;
import org.w3c.dom.Node;
import org.w3c.dom.NodeList;

/**
 * The channel desk (PLAN §14). The Partner network page (channel.partners, CRM users) lists the resellers of the
 * NexaCorp Partner Network, their channel managers and the customer accounts they manage. On /partners/graphql the
 * channel desk sees what a reseller's integration sees: impersonateReseller(reseller, pin) (gql.impersonate_reseller)
 * checks the support PIN the reseller gives the desk and returns a reseller session for eight hours, and
 * resellerAccounts(session, tier) (gql.reseller_accounts) lists the accounts the reseller manages, of one tier or all,
 * then its rebate statements. A sealed statement's key is withheld until Channel Finance countersigns it.
 */
public final class ResellerDesk {
    static final String RESELLERS = "/crm/channel/reseller";
    static final String BOUND_RESELLER = RESELLERS + "[@id=$id and desk/@pin-hash=$hash and @status='active']";
    static final String BOUND_ACCOUNTS = RESELLERS + "[@id=$id]/account[$tier='' or @tier=$tier]";
    static final String STATEMENTS = RESELLERS + "[@id=$id]/rebates/statement";
    static final Set<String> TIERS = Set.of("Gold", "Silver", "Registered");
    static final Duration SESSION = Duration.ofHours(8);
    static final String REFUSED = "The reseller or the support PIN is not correct.";
    static final String BAD_SESSION = "The reseller session is not valid or has expired. Start a new one.";
    /** Sessions are signed with a key the service generates when it starts. */
    private static final byte[] SESSION_KEY = new byte[32];

    static {
        new SecureRandom().nextBytes(SESSION_KEY);
    }

    private ResellerDesk() {
    }

    /** The Partner network page: resellers, their channel managers and the accounts they manage (no PINs, no keys). */
    public static Map<String, Object> partners(Call c) {
        c.requireRole("crm-read");
        c.expression(RESELLERS);
        List<Map<String, Object>> rows = new ArrayList<>();
        for (Element reseller : Xpath.elements(c.doc(), RESELLERS)) {
            Map<String, Object> row = new LinkedHashMap<>();
            row.put("id", reseller.getAttribute("id"));
            row.put("name", Util.childText(reseller, "name"));
            row.put("status", reseller.getAttribute("status"));
            row.put("joined", reseller.getAttribute("joined"));
            Element manager = Util.child(reseller, "manager");
            row.put("manager", manager == null ? "" : manager.getTextContent().trim());
            row.put("manager_ref", manager == null ? "" : manager.getAttribute("ref"));
            List<Map<String, Object>> accounts = new ArrayList<>();
            for (Element account : Util.children(reseller, "account")) {
                accounts.add(managed(account));
            }
            row.put("accounts", accounts);
            rows.add(row);
            c.select(reseller.getAttribute("id"));
        }
        Element channel = Xpath.element(c.doc(), "/crm/channel");
        Map<String, Object> out = new LinkedHashMap<>();
        out.put("programme", channel == null ? "" : channel.getAttribute("programme"));
        out.put("desk", channel == null ? "" : channel.getAttribute("desk"));
        out.put("resellers", rows);
        return out;
    }

    /** impersonateReseller: a reseller session when the support PIN matches exactly one active reseller. */
    public static Map<String, Object> impersonate(Call c) {
        Gql.partnerAccount(c);
        String id = Gql.arg(c, "reseller").trim();
        String pin = Gql.arg(c, "pin").trim();
        if (id.isEmpty() || pin.isEmpty()) {
            throw new OpError("validation", "Send the reseller id (such as RSL-04) and the reseller's support PIN.");
        }
        String hash = Util.sha256Hex(pin);
        Element reseller;
        try {
            reseller = c.secure() ? secureReseller(c, id, hash) : vulnerableReseller(c, id, hash);
        } catch (XPathExpressionException e) {
            reseller = null;
        }
        if (reseller == null) {
            throw new OpError("invalid_credentials", REFUSED);
        }
        String rid = reseller.getAttribute("id");
        Instant expires = Instant.now().plus(SESSION);
        c.select(rid);
        c.event("session.issued", rid);
        Map<String, Object> about = new LinkedHashMap<>();
        about.put("id", rid);
        about.put("name", Util.childText(reseller, "name"));
        Map<String, Object> out = new LinkedHashMap<>();
        out.put("token", sign(rid, expires.getEpochSecond()));
        out.put("expires", expires.toString().replaceAll("\\.\\d+Z$", "Z"));
        out.put("reseller", about);
        return Gql.data(out);
    }

    /** resellerAccounts: the reseller's accounts (one tier or all), then its rebate statements. */
    public static Map<String, Object> accounts(Call c) {
        Gql.partnerAccount(c);
        String rid = verify(Gql.arg(c, "session").trim());
        if (rid == null || Xpath.element(c.doc(), RESELLERS + "[@id=$id]", Map.of("id", rid)) == null) {
            throw new OpError("unauthenticated", BAD_SESSION);
        }
        String tier = Gql.arg(c, "tier").trim();
        List<Node> rows;
        try {
            rows = c.secure() ? secureAccounts(c, rid, tier) : vulnerableAccounts(c, rid, tier);
        } catch (XPathExpressionException e) {
            throw new OpError("internal", "The accounts could not be listed.");
        }
        List<Map<String, Object>> out = new ArrayList<>();
        for (Node row : rows) {
            Map<String, Object> record = record(row);
            if (record != null) {
                c.select(row instanceof Element e && "account".equals(e.getTagName()) ? e.getAttribute("number")
                        : rid + ":" + ((Element) row).getAttribute("quarter"));
                out.add(record);
            }
        }
        for (Element statement : Xpath.elements(c.doc(), STATEMENTS, Map.of("id", rid))) {
            Map<String, Object> record = record(statement);
            if (!"released".equals(statement.getAttribute("status"))) {
                record.put("key", null);
            }
            out.add(record);
        }
        return Gql.data(out);
    }

    // @region vulnerable
    // Root cause: the reseller id is pasted into the PIN check, so an id that ends the literal and adds `or …` makes
    // the PIN irrelevant; and the tier is pasted into the accounts query, whose rows are typed by element name, so a
    // tier that continues the path returns other records (a sealed rebate statement with its key) in the same list.
    static Element vulnerableReseller(Call c, String id, String hash) throws XPathExpressionException {
        String expr = RESELLERS + "[@id='" + id + "' and desk/@pin-hash='" + hash + "' and @status='active']";
        c.expression(expr);
        List<Element> found = Util.elements((NodeList) c.xpath().evaluate(expr, c.doc(), XPathConstants.NODESET));
        return found.size() == 1 && "reseller".equals(found.get(0).getTagName()) ? found.get(0) : null;
    }

    static List<Node> vulnerableAccounts(Call c, String rid, String tier) throws XPathExpressionException {
        String expr = RESELLERS + "[@id='" + rid + "']/account" + (tier.isEmpty() ? "" : "[@tier='" + tier + "']");
        c.expression(expr);
        return Util.nodes((NodeList) c.xpath().evaluate(expr, c.doc(), XPathConstants.NODESET));
    }
    // @endregion

    // @region secure
    // Defence: the reseller id and the PIN's hash are bound as $id and $hash, exactly one active reseller must match
    // and the hash is compared again in constant time; the tier must be Gold, Silver or Registered and is bound as
    // $tier, and only account elements are returned.
    static Element secureReseller(Call c, String id, String hash) throws XPathExpressionException {
        c.expression(BOUND_RESELLER);
        List<Element> found = Util.elements((NodeList) c.xpath(Map.of("id", id, "hash", hash))
                .evaluate(BOUND_RESELLER, c.doc(), XPathConstants.NODESET));
        if (found.size() != 1) {
            return null;
        }
        Element desk = Util.child(found.get(0), "desk");
        return desk != null && Util.constantTimeEquals(desk.getAttribute("pin-hash"), hash) ? found.get(0) : null;
    }

    static List<Node> secureAccounts(Call c, String rid, String tier) throws XPathExpressionException {
        if (!tier.isEmpty() && !TIERS.contains(tier)) {
            throw new OpError("validation", "tier is Gold, Silver or Registered.");
        }
        c.expression(BOUND_ACCOUNTS);
        List<Node> out = new ArrayList<>();
        for (Element e : Util.elements((NodeList) c.xpath(Map.of("id", rid, "tier", tier))
                .evaluate(BOUND_ACCOUNTS, c.doc(), XPathConstants.NODESET))) {
            if ("account".equals(e.getTagName())) {
                out.add(e);
            }
        }
        return out;
    }
    // @endregion

    /** A channel record as its GraphQL type (ChannelRecord = ManagedAccount | RebateStatement), by element name. */
    static Map<String, Object> record(Node node) {
        if (!(node instanceof Element e)) {
            return null;
        }
        if ("account".equals(e.getTagName())) {
            Map<String, Object> m = managed(e);
            m.put("__typename", "ManagedAccount");
            return m;
        }
        if ("statement".equals(e.getTagName())) {
            Map<String, Object> m = new LinkedHashMap<>();
            m.put("__typename", "RebateStatement");
            m.put("quarter", e.getAttribute("quarter"));
            m.put("amount", e.getAttribute("amount").isEmpty() ? null
                    : new BigDecimal(e.getAttribute("amount")).doubleValue());
            Node parent = e.getParentNode();
            m.put("currency", parent instanceof Element p && !p.getAttribute("currency").isEmpty()
                    ? p.getAttribute("currency") : "GBP");
            m.put("status", e.getAttribute("status").toUpperCase(java.util.Locale.ROOT));
            m.put("key", Util.blankToNull(e.getAttribute("key")));
            return m;
        }
        return null;
    }

    static Map<String, Object> managed(Element account) {
        Map<String, Object> m = new LinkedHashMap<>();
        m.put("number", account.getAttribute("number"));
        m.put("company", Util.childText(account, "company"));
        m.put("tier", account.getAttribute("tier"));
        String rate = Util.childText(account, "rebate-rate");
        m.put("rebateRate", rate.isEmpty() ? null : Double.parseDouble(rate));
        m.put("status", account.getAttribute("status"));
        return m;
    }

    // ------------------------------------------------------------------------------------------ sessions

    static String sign(String rid, long expires) {
        String body = Base64.getUrlEncoder().withoutPadding()
                .encodeToString((rid + "|" + expires).getBytes(StandardCharsets.UTF_8));
        return "rss_" + body + "." + mac(body);
    }

    /** The reseller id of a valid, unexpired session, or null. */
    static String verify(String token) {
        if (!token.startsWith("rss_") || token.indexOf('.') < 0 || token.length() > 200) {
            return null;
        }
        String body = token.substring(4, token.lastIndexOf('.'));
        String sig = token.substring(token.lastIndexOf('.') + 1);
        if (!Util.constantTimeEquals(mac(body), sig)) {
            return null;
        }
        String decoded;
        try {
            decoded = new String(Base64.getUrlDecoder().decode(body), StandardCharsets.UTF_8);
        } catch (IllegalArgumentException e) {
            return null;
        }
        int bar = decoded.lastIndexOf('|');
        if (bar < 1) {
            return null;
        }
        try {
            return Long.parseLong(decoded.substring(bar + 1)) > Instant.now().getEpochSecond()
                    ? decoded.substring(0, bar) : null;
        } catch (NumberFormatException e) {
            return null;
        }
    }

    private static String mac(String body) {
        try {
            Mac mac = Mac.getInstance("HmacSHA256");
            mac.init(new SecretKeySpec(SESSION_KEY, "HmacSHA256"));
            return HexFormat.of().formatHex(mac.doFinal(body.getBytes(StandardCharsets.UTF_8))).substring(0, 40);
        } catch (GeneralSecurityException e) {
            throw new IllegalStateException("HmacSHA256 is not available", e);
        }
    }
}
