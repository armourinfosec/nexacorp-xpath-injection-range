package com.nexacorp.crm;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import javax.xml.xpath.XPath;
import org.w3c.dom.Document;

/**
 * One operation on one lab: its parameters, the actor, the lab's document and mode, and what the response
 * reports in meta (expression, selected ids, event). Created while the lab's lock is held.
 */
public final class Call {
    public static final int MAX_PARAM_LENGTH = 512;

    private final String op;
    private final LabStore store;
    private final LabStore.Lab lab;
    private final String mode;
    private final Map<String, Object> params;
    private final Actor actor;
    private final List<String> selected = new ArrayList<>();
    private String expression;
    private Map<String, Object> event;
    private String reportedMode;
    private String trigger;
    private String errorKind;

    Call(String op, LabStore store, LabStore.Lab lab, Map<String, Object> params, Actor actor) {
        this.op = op;
        this.store = store;
        this.lab = lab;
        this.mode = lab.mode();
        this.params = params == null ? Map.of() : params;
        this.actor = actor;
    }

    public String op() {
        return op;
    }

    public LabStore.Lab lab() {
        return lab;
    }

    public Document doc() {
        return lab.doc();
    }

    public String mode() {
        return mode;
    }

    public boolean secure() {
        return Config.SECURE.equals(mode);
    }

    // ------------------------------------------------------------------------------------------ input

    /** A string parameter ("" when missing). Values over 512 characters are refused in both modes. */
    public String str(String name) {
        Object v = params.get(name);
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
        if (s.length() > MAX_PARAM_LENGTH) {
            throw new OpError("validation", "That value is too long.");
        }
        return s;
    }

    /** A string parameter, or the fallback when it is missing or blank. */
    /** A request body relayed as text (REST JSON, SOAP envelopes): allowed past 512 characters, up to max. */
    public String raw(String name, int max) {
        Object v = params.get(name);
        String s = v instanceof String str ? str : "";
        if (s.length() > max) {
            throw new OpError("validation", "The request is too large.");
        }
        return s;
    }

    public String str(String name, String fallback) {
        String s = str(name);
        return s.isBlank() ? fallback : s;
    }

    /** A list of strings (a single string counts as a one-element list). */
    public List<String> strings(String name) {
        Object v = params.get(name);
        List<String> out = new ArrayList<>();
        if (v instanceof List<?> list) {
            for (Object o : list) {
                if (o instanceof String s && s.length() <= MAX_PARAM_LENGTH) {
                    out.add(s);
                } else {
                    throw new OpError("validation", "Check the value you entered and try again.");
                }
            }
        } else if (v instanceof String s && !s.isEmpty()) {
            out.add(str(name));
        }
        return out;
    }

    /** A GraphQL field's arguments: the portal sends {"args": {...}, "parent": ...}. Empty when there are none. */
    @SuppressWarnings("unchecked")
    public Map<String, Object> graphqlArgs() {
        return params.get("args") instanceof Map<?, ?> m ? (Map<String, Object>) m : Map.of();
    }

    public Actor actor() {
        return actor;
    }

    public String actorId() {
        return actor == null ? "" : actor.id();
    }

    public boolean actorHas(String role) {
        return actor != null && actor.has(role);
    }

    public void requireRole(String role) {
        if (!actorHas(role)) {
            throw new OpError("forbidden", "You don't have access to this page.");
        }
    }

    // ------------------------------------------------------------------------------------------ XPath

    /** A fresh XPath object (no variables, secure processing on). */
    public XPath xpath() {
        return Xpath.create();
    }

    /** A fresh XPath object whose $variables come from an XPathVariableResolver. */
    public XPath xpath(Map<String, ?> variables) {
        return Xpath.create(variables);
    }

    // ------------------------------------------------------------------------------------------ meta

    public void expression(String expr) {
        this.expression = expr;
    }

    public String expression() {
        return expression;
    }

    public void select(String id) {
        if (id != null && !id.isEmpty()) {
            selected.add(id);
        }
    }

    public List<String> selected() {
        return selected;
    }

    public void event(String type, String object) {
        Map<String, Object> e = new LinkedHashMap<>();
        e.put("type", type);
        e.put("object", object);
        this.event = e;
    }

    Map<String, Object> event() {
        return event;
    }

    /** Overrides meta.mode (a report run reports the mode it executed in). */
    public void reportMode(String m) {
        this.reportedMode = m;
    }

    String reportedMode() {
        return reportedMode == null ? mode : reportedMode;
    }

    /** error_kind for a reply that is not an OpError (an API answer with an error status). */
    public void errorKind(String kind) {
        this.errorKind = kind;
    }

    String errorKind() {
        return errorKind;
    }

    public void trigger(String t) {
        this.trigger = t;
    }

    String trigger() {
        return trigger;
    }

    /** Writes the lab's snapshot after a change (the lock is held by the caller). */
    public void save() {
        store.snapshot(lab);
    }
}
