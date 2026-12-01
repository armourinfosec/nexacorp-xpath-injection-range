package com.nexacorp.crm;

import java.util.ArrayList;
import java.util.List;
import java.util.Map;

/** The signed-in user the portal sends with each request (null for anonymous requests). */
public record Actor(String id, String kind, String display, List<String> roles) {

    public static Actor from(Object value) {
        if (!(value instanceof Map<?, ?> m)) {
            return null;
        }
        List<String> roles = new ArrayList<>();
        if (m.get("roles") instanceof List<?> list) {
            for (Object r : list) {
                if (r instanceof String s) {
                    roles.add(s);
                }
            }
        }
        return new Actor(text(m.get("id")), text(m.get("kind")), text(m.get("display")), List.copyOf(roles));
    }

    private static String text(Object o) {
        return o instanceof String s ? s : (o == null ? "" : String.valueOf(o));
    }

    public boolean has(String role) {
        return roles.contains(role);
    }
}
