package com.nexacorp.crm.labs;

import com.nexacorp.crm.Actor;
import com.nexacorp.crm.Call;
import com.nexacorp.crm.Json;
import com.nexacorp.crm.OpError;
import com.nexacorp.crm.Util;
import com.nexacorp.crm.Xpath;
import java.util.LinkedHashMap;
import java.util.Map;
import org.w3c.dom.Element;

/**
 * Shared pieces of the partner GraphQL resolvers (PLAN §13): the portal sends {"args": {...}, "parent": ...} and
 * takes the field's value from {"data": ...}.
 */
public final class Gql {
    private Gql() {
    }

    /** A string argument ("" when missing). Values over 512 characters are refused in both modes. */
    static String arg(Call c, String name) {
        Object v = c.graphqlArgs().get(name);
        String s;
        if (v == null) {
            s = "";
        } else if (v instanceof String str) {
            s = str;
        } else if (v instanceof Number || v instanceof Boolean) {
            s = Json.write(v);
        } else {
            throw new OpError("validation", "Check the value you entered and try again.");
        }
        if (s.length() > Call.MAX_PARAM_LENGTH) {
            throw new OpError("validation", "That value is too long.");
        }
        return s;
    }

    /** The active portal account of the partner token the portal authenticated. */
    static Element partnerAccount(Call c) {
        Actor actor = c.actor();
        if (actor == null) {
            throw new OpError("unauthenticated", "Sign in with partnerLogin first.");
        }
        if (!"customer".equals(actor.kind())) {
            throw new OpError("forbidden", "Your account can't use this field.");
        }
        Element account = Xpath.element(c.doc(), "/crm/portal-accounts/account[@id=$id and @status='active']",
                Map.of("id", actor.id()));
        if (account == null) {
            throw new OpError("forbidden", "This partner account is not active.");
        }
        return account;
    }

    /** The customer record a portal account belongs to (company/@ref). */
    static String customerOf(Element account) {
        Element company = Util.child(account, "company");
        return company == null ? "" : company.getAttribute("ref");
    }

    /** The operation result for one field: {"data": value} (value may be null). */
    static Map<String, Object> data(Object value) {
        Map<String, Object> m = new LinkedHashMap<>();
        m.put("data", value);
        return m;
    }
}
