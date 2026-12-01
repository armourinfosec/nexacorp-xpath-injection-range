package com.nexacorp.crm;

import java.time.Instant;
import java.time.temporal.ChronoUnit;

/** One-line service log on stderr. Never pass per-reset values or passwords to it. */
public final class Log {
    private static volatile boolean quiet = Boolean.getBoolean("crm.log.quiet");

    private Log() {
    }

    public static void quiet(boolean value) {
        quiet = value;
    }

    public static void info(String message) {
        write("INFO", message);
    }

    public static void warn(String message) {
        write("WARN", message);
    }

    public static void error(String message, Throwable t) {
        write("ERROR", message + (t == null ? "" : ": " + t));
    }

    private static void write(String level, String message) {
        if (quiet && !"ERROR".equals(level)) {
            return;
        }
        System.err.println(Instant.now().truncatedTo(ChronoUnit.MILLIS) + " crm " + level + " " + message);
    }
}
