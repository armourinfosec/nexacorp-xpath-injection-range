package com.nexacorp.crm.labs;

import com.nexacorp.crm.Call;
import com.nexacorp.crm.OpError;
import com.nexacorp.crm.Util;
import com.nexacorp.crm.Xpath;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.regex.Pattern;
import javax.xml.xpath.XPathConstants;
import javax.xml.xpath.XPathExpressionException;
import org.w3c.dom.Element;

/**
 * Analytics e-mail digests and the board forecasts. A digest is a saved customer segment with a schedule:
 * the Email digests page (digests.list, digests.preview: how many active customers the digest's segment matches),
 * GET and POST /api/v2/digests (rest.digests_list, rest.digest_create), and the v1 route the page's script still
 * calls, POST /api/v1/digests[/{id}] (rest.v1_digest_save). Board forecasts are released with an unlock code:
 * POST /api/v2/forecasts/{id}/unlock (rest.forecast_unlock, ten attempts per five minutes).
 */
public final class ForecastDigests {
    static final List<String> SEGMENTS = List.of("Standard", "Silver", "Gold", "Strategic");
    static final String DIGESTS = "/crm/reporting/digests/digest";
    static final String MINE = DIGESTS + "[@owner=$owner]";
    static final String ONE = DIGESTS + "[@id=$id and @owner=$owner]";
    static final String BOUND_PREVIEW = "count(/crm/customers/customer[@segment=$segment and @status='active'])";
    static final String FORECAST = "/crm/finance/forecasts/forecast[@id=$id]";
    static final Pattern DIGEST_ID = Pattern.compile("D-\\d{4}");
    static final Pattern SCHEDULE = Pattern.compile("[A-Za-z0-9 :,]{1,40}");
    static final int MAX_NAME = 80;
    static final int MAX_SEGMENT = 200;
    static final int MAX_DIGESTS = 50;
    static final String ROLE = "analytics";

    private ForecastDigests() {
    }

    // ------------------------------------------------------------------------------------------ digests

    /** The Email digests page: the signed-in analyst's digests. */
    public static Map<String, Object> list(Call c) {
        c.requireRole(ROLE);
        Map<String, Object> out = new LinkedHashMap<>();
        out.put("digests", mine(c));
        out.put("segments", SEGMENTS);
        return out;
    }

    /** GET /api/v2/digests. */
    public static Map<String, Object> listRest(Call c) {
        if (!c.actorHas(ROLE)) {
            return Rest.error(c, 403, "forbidden", "Digests are available to the analytics team.", "forbidden");
        }
        return Rest.reply(Map.of("digests", mine(c)));
    }

    /** POST /api/v2/digests: the current API validates the segment in both builds. */
    public static Map<String, Object> create(Call c) {
        if (!c.actorHas(ROLE)) {
            return Rest.error(c, 403, "forbidden", "Digests are available to the analytics team.", "forbidden");
        }
        Map<String, Object> body = Rest.jsonObject(c);
        String problem = fields(body);
        if (problem == null && !SEGMENTS.contains(text(body, "segment"))) {
            problem = "segment must be one of Standard, Silver, Gold or Strategic.";
        }
        if (problem != null) {
            return Rest.error(c, 400, "invalid_request", problem, "validation");
        }
        Element digest = save(c, null, body);
        return digest == null ? tooMany(c) : Rest.reply(201, digest(digest));
    }

    /** POST /api/v1/digests (create) and POST /api/v1/digests/{id} (update): the route the page's script calls. */
    public static Map<String, Object> v1Save(Call c) {
        if (!c.actorHas(ROLE)) {
            return Rest.error(c, 403, "forbidden", "Access is denied", "forbidden");
        }
        Map<String, Object> body = Rest.jsonObject(c);
        String id = c.str("id").trim();
        Element existing = null;
        if (!id.isEmpty()) {
            existing = DIGEST_ID.matcher(id).matches() ? own(c, id) : null;
            if (existing == null) {
                return Rest.error(c, 404, "not_found", "Digest not found", "not_found");
            }
        }
        String problem = fields(body);
        if (problem == null && !(c.secure() ? secureAccept(text(body, "segment"))
                : vulnerableAccept(text(body, "segment")))) {
            problem = "segment must be one of Standard, Silver, Gold or Strategic.";
        }
        if (problem != null) {
            return Rest.error(c, 400, "invalid_request", problem, "validation");
        }
        Element digest = save(c, existing, body);
        if (digest == null) {
            return tooMany(c);
        }
        Map<String, Object> out = new LinkedHashMap<>();
        out.put("digestId", digest.getAttribute("id"));
        out.put("name", Util.childText(digest, "name"));
        out.put("segment", Util.childText(digest, "segment"));
        out.put("schedule", Util.childText(digest, "schedule"));
        out.put("updatedAt", digest.getAttribute("updated"));
        return Rest.reply(existing == null ? 201 : 200, out);
    }

    /** The digest page: how many active customers the digest's saved segment matches (errors are not shown). */
    public static Map<String, Object> preview(Call c) {
        c.requireRole(ROLE);
        String id = c.str("id").trim();
        Element digest = DIGEST_ID.matcher(id).matches() ? own(c, id) : null;
        if (digest == null) {
            throw new OpError("not_found", "That digest doesn't exist.");
        }
        c.select(id);
        String segment = Util.childText(digest, "segment");
        Object matches;
        try {
            matches = Math.round(c.secure() ? securePreview(c, segment) : vulnerablePreview(c, segment));
        } catch (XPathExpressionException e) {
            c.errorKind("query_error");
            matches = null;
        }
        Map<String, Object> out = new LinkedHashMap<>();
        out.put("digest", digest(digest));
        out.put("matches", matches);
        return out;
    }

    // @region vulnerable
    // Root cause: the v1 route stores any segment (only its length is checked), and the digest page later pastes
    // the stored segment into a quoted literal of the preview's count. The page shows only the count, so the
    // injected condition is read one true or false answer at a time.
    static boolean vulnerableAccept(String segment) {
        return !segment.isBlank() && segment.length() <= MAX_SEGMENT;
    }

    static double vulnerablePreview(Call c, String segment) throws XPathExpressionException {
        String expr = "count(/crm/customers/customer[@segment='" + segment + "' and @status='active'])";
        c.expression(expr);
        return (Double) c.xpath().evaluate(expr, c.doc(), XPathConstants.NUMBER);
    }
    // @endregion

    // @region secure
    // Defence: every route accepts only the four segments, and the preview binds the stored segment as $segment,
    // so a value stored before the fix is compared as text.
    static boolean secureAccept(String segment) {
        return SEGMENTS.contains(segment);
    }

    static double securePreview(Call c, String segment) throws XPathExpressionException {
        c.expression(BOUND_PREVIEW);
        return (Double) c.xpath(Map.of("segment", segment)).evaluate(BOUND_PREVIEW, c.doc(), XPathConstants.NUMBER);
    }
    // @endregion

    // ------------------------------------------------------------------------------------------ forecasts

    /** POST /api/v2/forecasts/{id}/unlock {"code": ...}: the board pack of a forecast, for its unlock code. */
    public static Map<String, Object> unlock(Call c) {
        if (c.actorId().isEmpty()) {
            throw new OpError("unauthorized", "Sign in first.");
        }
        String id = c.str("id").trim();
        Object code = Rest.jsonObject(c).get("code");
        if (!(code instanceof String sent) || sent.isBlank() || sent.length() > 64) {
            return Rest.error(c, 400, "invalid_request", "Send {\"code\": \"<unlock code>\"}.", "validation");
        }
        if (!c.lab().limiter().tryAcquire("forecast.unlock:" + c.actorId())) {
            return Rest.error(c, 429, "rate_limited", "Too many unlock attempts. Try again in a few minutes.",
                    "rate_limited");
        }
        c.expression(FORECAST);
        Element forecast = Xpath.element(c.doc(), FORECAST, Map.of("id", id));
        if (forecast == null) {
            return Rest.error(c, 404, "not_found", "No forecast has that id.", "not_found");
        }
        String expected = forecast.getAttribute("unlock-code");
        if (expected.isEmpty() || !Util.constantTimeEquals(expected, sent.trim())) {
            return Rest.error(c, 403, "invalid_code", "The unlock code is incorrect.", "invalid_credentials");
        }
        c.select(id);
        Element pack = Util.child(forecast, "board-pack");
        Map<String, Object> out = new LinkedHashMap<>();
        Map<String, Object> about = new LinkedHashMap<>();
        about.put("id", id);
        about.put("title", Util.childText(forecast, "title"));
        about.put("status", forecast.getAttribute("status"));
        out.put("forecast", about);
        Map<String, Object> boardPack = new LinkedHashMap<>();
        boardPack.put("reference", pack == null ? "" : pack.getAttribute("reference"));
        boardPack.put("pages", pack == null ? null : Util.number(pack.getAttribute("pages")));
        out.put("board_pack", boardPack);
        return Rest.reply(out);
    }

    // ------------------------------------------------------------------------------------------ helpers

    static List<Map<String, Object>> mine(Call c) {
        c.expression(MINE);
        List<Map<String, Object>> out = new ArrayList<>();
        for (Element d : Xpath.elements(c.doc(), MINE, Map.of("owner", c.actorId()))) {
            out.add(digest(d));
        }
        return out;
    }

    static Element own(Call c, String id) {
        return Xpath.element(c.doc(), ONE, Map.of("id", id, "owner", c.actorId()));
    }

    static String text(Map<String, Object> body, String key) {
        return body.get(key) instanceof String s ? s.trim() : "";
    }

    /** Checks the fields every route checks: a name and a schedule. */
    static String fields(Map<String, Object> body) {
        String name = text(body, "name");
        if (name.isEmpty() || name.length() > MAX_NAME) {
            return "name is required (up to " + MAX_NAME + " characters).";
        }
        if (!SCHEDULE.matcher(text(body, "schedule")).matches()) {
            return "schedule is required, for example \"Mondays 07:00\".";
        }
        if (text(body, "segment").isEmpty()) {
            return "segment is required.";
        }
        return null;
    }

    /** Creates (existing == null) or updates a digest; null when the analyst already has too many. */
    static Element save(Call c, Element existing, Map<String, Object> body) {
        Element digest = existing;
        if (digest == null) {
            Element digests = Util.ensureChild(Util.ensureChild(c.doc().getDocumentElement(), "reporting"),
                    "digests");
            if (Xpath.elements(c.doc(), MINE, Map.of("owner", c.actorId())).size() >= MAX_DIGESTS) {
                return null;
            }
            int next = Util.maxSuffix(Xpath.elements(c.doc(), DIGESTS), "id", "D-") + 1;
            digest = c.doc().createElement("digest");
            digest.setAttribute("id", String.format("D-%04d", next));
            digest.setAttribute("owner", c.actorId());
            digest.setAttribute("created", Util.now());
            for (String field : List.of("name", "segment", "schedule")) {
                digest.appendChild(c.doc().createElement(field));
            }
            digests.appendChild(digest);
        }
        for (String field : List.of("name", "segment", "schedule")) {
            Util.ensureChild(digest, field).setTextContent(text(body, field));
        }
        digest.setAttribute("updated", Util.now());
        c.select(digest.getAttribute("id"));
        c.save();
        return digest;
    }

    static Map<String, Object> tooMany(Call c) {
        return Rest.error(c, 409, "limit_reached", "You can keep up to " + MAX_DIGESTS + " digests.", "validation");
    }

    static Map<String, Object> digest(Element d) {
        Map<String, Object> m = new LinkedHashMap<>();
        m.put("id", d.getAttribute("id"));
        m.put("name", Util.childText(d, "name"));
        m.put("segment", Util.childText(d, "segment"));
        m.put("schedule", Util.childText(d, "schedule"));
        m.put("created", d.getAttribute("created"));
        m.put("updated", Util.blankToNull(d.getAttribute("updated")));
        return m;
    }
}
