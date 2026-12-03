package com.nexacorp.crm.labs;

import com.nexacorp.crm.Call;
import com.nexacorp.crm.Json;
import com.nexacorp.crm.OpError;
import java.util.LinkedHashMap;
import java.util.Map;

/** Shared pieces of the REST v2 operations (PLAN §13): JSON replies the portal relays unchanged. */
public final class Rest {
    public static final int MAX_BODY = 16 * 1024;

    private Rest() {
    }

    public static Map<String, Object> reply(int status, Object payload) {
        Map<String, Object> m = new LinkedHashMap<>();
        m.put("status", status);
        m.put("content_type", "application/json");
        m.put("body", Json.write(payload));
        return m;
    }

    public static Map<String, Object> reply(Object payload) {
        return reply(200, payload);
    }

    public static Map<String, Object> error(Call c, int status, String code, String message, String kind) {
        c.errorKind(kind);
        return reply(status, Map.of("error", Map.of("code", code, "message", message)));
    }

    /** The JSON object body of the request. */
    public static Map<String, Object> jsonObject(Call c) {
        Object parsed;
        try {
            parsed = Json.parse(c.raw("body", MAX_BODY));
        } catch (Json.ParseException e) {
            throw new OpError("validation", "The request body is not valid JSON.");
        }
        if (!(parsed instanceof Map<?, ?> m)) {
            throw new OpError("validation", "The request body must be a JSON object.");
        }
        @SuppressWarnings("unchecked")
        Map<String, Object> body = (Map<String, Object>) m;
        return body;
    }
}
