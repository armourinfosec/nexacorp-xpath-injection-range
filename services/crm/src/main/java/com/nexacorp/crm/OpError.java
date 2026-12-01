package com.nexacorp.crm;

/** A business error returned to the caller as {"ok": false, "error": {"kind", "message", "detail"?}}. */
public final class OpError extends RuntimeException {
    private static final long serialVersionUID = 1L;
    private final String kind;
    private final String detail;

    public OpError(String kind, String message) {
        this(kind, message, null);
    }

    public OpError(String kind, String message, String detail) {
        super(message, null, false, false);
        this.kind = kind;
        this.detail = detail;
    }

    public String kind() {
        return kind;
    }

    public String detail() {
        return detail;
    }
}
