package com.nexacorp.crm.labs;

import com.nexacorp.crm.Call;
import com.nexacorp.crm.Util;
import com.nexacorp.crm.Xpath;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import javax.xml.xpath.XPathConstants;
import javax.xml.xpath.XPathExpressionException;
import org.w3c.dom.Attr;
import org.w3c.dom.Element;
import org.w3c.dom.NamedNodeMap;
import org.w3c.dom.Node;
import org.w3c.dom.NodeList;

/**
 * Partner integrations: the Integrations admin page (integrations.clients: the registered API clients, without
 * their secrets), the OAuth 2.0 client-credentials token endpoint POST /api/v2/oauth/token (rest.oauth_token, the
 * portal issues the access token for the client the service authenticated), and the reseller admin API
 * GET /api/v2/partners/admin/accounts?tier= (rest.partner_admin_accounts, scope partners:admin), which lists the
 * customer accounts the calling reseller manages.
 */
public final class ResellerClients {
    static final String CLIENTS = "/crm/integrations/clients/client";
    static final String PARTNER_SCOPE = "partners:admin";
    static final Set<String> TIERS = Set.of("Gold", "Silver", "Registered");
    static final String BOUND_CLIENT = CLIENTS + "[@id=$id and secret-hash=$hash and @status='active']";
    static final String BOUND_ACCOUNTS = "/crm/channel/reseller[@client=$client]/account[$tier='' or @tier=$tier]";

    private ResellerClients() {
    }

    /** The Integrations page: API clients and the resellers they belong to (no secrets). */
    public static Map<String, Object> clients(Call c) {
        c.requireRole("report-author");
        c.expression(CLIENTS);
        List<Map<String, Object>> rows = new ArrayList<>();
        for (Element client : Xpath.elements(c.doc(), CLIENTS)) {
            Map<String, Object> row = new LinkedHashMap<>();
            row.put("id", client.getAttribute("id"));
            row.put("name", Util.childText(client, "name"));
            row.put("grant", Util.childText(client, "grant"));
            row.put("scope", Util.childText(client, "scope"));
            row.put("owner", Util.childText(client, "owner"));
            row.put("status", client.getAttribute("status"));
            row.put("created", Util.childText(client, "created"));
            Element reseller = reseller(c, client.getAttribute("id"));
            row.put("reseller", reseller == null ? null : reseller.getAttribute("id"));
            row.put("reseller_name", reseller == null ? null : Util.childText(reseller, "name"));
            rows.add(row);
        }
        Element list = Xpath.element(c.doc(), "/crm/integrations/clients");
        Map<String, Object> out = new LinkedHashMap<>();
        out.put("token_endpoint", list == null ? "" : list.getAttribute("issuer"));
        out.put("clients", rows);
        return out;
    }

    /** OAuth 2.0 client credentials grant: authenticates the client; the portal issues the token. */
    public static Map<String, Object> token(Call c) {
        String grant = c.str("grant_type").trim();
        String id = c.str("client_id");
        String secret = c.str("client_secret");
        if (grant.isEmpty() || id.isBlank() || secret.isEmpty()) {
            return oauthError(c, 400, "invalid_request",
                    "grant_type, client_id and client_secret are required.", "validation");
        }
        if (!"client_credentials".equals(grant)) {
            return oauthError(c, 400, "unsupported_grant_type", "Only the client_credentials grant is supported.",
                    "validation");
        }
        String hash = Util.sha256Hex(secret);
        Element client;
        try {
            client = c.secure() ? secureClient(c, id, hash) : vulnerableClient(c, id, hash);
        } catch (XPathExpressionException e) {
            client = null;
        }
        if (client == null) {
            return oauthError(c, 401, "invalid_client", "Client authentication failed.", "invalid_credentials");
        }
        String clientId = client.getAttribute("id");
        Element reseller = reseller(c, clientId);
        c.select(clientId);
        c.event("session.issued", clientId);
        Map<String, Object> out = new LinkedHashMap<>();
        out.put("id", clientId);
        out.put("name", Util.childText(client, "name"));
        out.put("scope", Util.childText(client, "scope"));
        out.put("reseller", reseller == null ? null : reseller.getAttribute("id"));
        return Rest.reply(Map.of("client", out));
    }

    /** The reseller admin API: the customer accounts the calling reseller manages, optionally of one tier. */
    public static Map<String, Object> accounts(Call c) {
        if (!"integration".equals(c.actor() == null ? "" : c.actor().kind()) || !c.actorHas(PARTNER_SCOPE)) {
            return Rest.error(c, 403, "insufficient_scope", "This endpoint needs a token with the partners:admin "
                    + "scope.", "forbidden");
        }
        String client = c.actorId();
        String tier = c.str("tier").trim();
        Element reseller = reseller(c, client);
        if (reseller == null) {
            return Rest.error(c, 404, "not_found", "No reseller is registered for this client.", "not_found");
        }
        List<Element> rows;
        try {
            rows = c.secure() ? secureAccounts(c, client, tier) : vulnerableAccounts(c, client, tier);
        } catch (XPathExpressionException e) {
            return Rest.error(c, 500, "internal", "The accounts could not be listed.", "query_error");
        }
        if (rows == null) {
            return Rest.error(c, 400, "invalid_tier", "tier must be Gold, Silver or Registered.", "validation");
        }
        List<Map<String, Object>> accounts = new ArrayList<>();
        for (Element row : rows) {
            c.select(row.getAttribute("number"));
            accounts.add(record(row));
        }
        Map<String, Object> out = new LinkedHashMap<>();
        Map<String, Object> about = new LinkedHashMap<>();
        about.put("id", reseller.getAttribute("id"));
        about.put("name", Util.childText(reseller, "name"));
        about.put("escrow", reseller.getAttribute("escrow"));
        out.put("reseller", about);
        out.put("tier", tier.isEmpty() ? null : tier);
        out.put("count", accounts.size());
        out.put("accounts", accounts);
        return Rest.reply(out);
    }

    // @region vulnerable
    // Root cause: the client id is pasted into the credentials lookup, so a client id that ends the literal and
    // adds `or …` takes the secret check out of the predicate; the tier filter of the admin API is pasted into a
    // quoted literal too, so a tier that closes the step can add any node of the document with a union.
    static Element vulnerableClient(Call c, String id, String hash) throws XPathExpressionException {
        String expr = CLIENTS + "[@id='" + id + "' and secret-hash='" + hash + "' and @status='active']";
        c.expression(expr);
        List<Element> found = Util.elements((NodeList) c.xpath().evaluate(expr, c.doc(), XPathConstants.NODESET));
        return found.size() == 1 ? found.get(0) : null;
    }

    static List<Element> vulnerableAccounts(Call c, String client, String tier) throws XPathExpressionException {
        String expr = "/crm/channel/reseller[@client='" + client + "']/account"
                + (tier.isEmpty() ? "" : "[@tier='" + tier + "']");
        c.expression(expr);
        return Util.elements((NodeList) c.xpath().evaluate(expr, c.doc(), XPathConstants.NODESET));
    }
    // @endregion

    // @region secure
    // Defence: the client id and the secret's hash are bound as $id and $hash, exactly one active client must
    // match and the hash is compared again in constant time; the tier must be one of the three tiers and is bound
    // as $tier with the client as $client.
    static Element secureClient(Call c, String id, String hash) throws XPathExpressionException {
        c.expression(BOUND_CLIENT);
        List<Element> found = Util.elements((NodeList) c.xpath(Map.of("id", id, "hash", hash))
                .evaluate(BOUND_CLIENT, c.doc(), XPathConstants.NODESET));
        if (found.size() != 1 || !Util.constantTimeEquals(Util.childText(found.get(0), "secret-hash"), hash)) {
            return null;
        }
        return found.get(0);
    }

    static List<Element> secureAccounts(Call c, String client, String tier) throws XPathExpressionException {
        if (!tier.isEmpty() && !TIERS.contains(tier)) {
            return null;
        }
        c.expression(BOUND_ACCOUNTS);
        return Util.elements((NodeList) c.xpath(Map.of("client", client, "tier", tier))
                .evaluate(BOUND_ACCOUNTS, c.doc(), XPathConstants.NODESET));
    }
    // @endregion

    static Element reseller(Call c, String client) {
        return Xpath.element(c.doc(), "/crm/channel/reseller[@client=$client]", Map.of("client", client));
    }

    /** A record as JSON: its type, its attributes, then the text of its child elements that hold only text. */
    static Map<String, Object> record(Element e) {
        Map<String, Object> m = new LinkedHashMap<>();
        m.put("object", e.getTagName());
        NamedNodeMap attrs = e.getAttributes();
        for (int i = 0; i < attrs.getLength(); i++) {
            Attr a = (Attr) attrs.item(i);
            m.put(a.getName().replace('-', '_'), a.getValue());
        }
        for (Node n = e.getFirstChild(); n != null; n = n.getNextSibling()) {
            if (n instanceof Element child && Util.elements(child.getChildNodes()).isEmpty()) {
                m.putIfAbsent(child.getTagName().replace('-', '_'), child.getTextContent().trim());
            }
        }
        return m;
    }

    static Map<String, Object> oauthError(Call c, int status, String error, String description, String kind) {
        c.errorKind(kind);
        return Rest.reply(status, Map.of("error", error, "error_description", description));
    }
}
