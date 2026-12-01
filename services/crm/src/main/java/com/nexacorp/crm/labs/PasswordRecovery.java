package com.nexacorp.crm.labs;

import com.nexacorp.crm.Call;
import com.nexacorp.crm.Log;
import com.nexacorp.crm.OpError;
import com.nexacorp.crm.Util;
import com.nexacorp.crm.Xpath;
import java.time.Duration;
import java.time.Instant;
import java.util.Locale;
import java.util.Map;
import java.util.regex.Pattern;
import javax.xml.xpath.XPathConstants;
import org.w3c.dom.Element;

/** Customer portal password recovery (portal.request_recovery, portal.recover). */
public final class PasswordRecovery {
    static final Pattern ACCOUNT_NUMBER = Pattern.compile("^CA-\\d{5}$");
    static final String SENT = "If those details match an account, we've e-mailed a link to reset your password.";
    static final String INVALID_CODE = "That recovery code isn't valid or has expired.";
    static final Duration CODE_LIFETIME = Duration.ofHours(24);

    private PasswordRecovery() {
    }

    public static Map<String, Object> requestRecovery(Call c) {
        String number = c.str("number").trim();
        String email = c.str("email").trim();
        if (!ACCOUNT_NUMBER.matcher(number).matches()) {
            throw new OpError("validation",
                    "Enter your account number as shown on your invoice, for example CA-10001.");
        }
        Element account = c.secure() ? secureFind(c, number, email) : vulnerableFind(c, number, email);
        if (account != null && "account".equals(account.getTagName()) && issueCode(account)) {
            Log.info("recovery e-mail queued for " + account.getAttribute("id"));
            c.save();
        }
        return Map.of("message", SENT);
    }

    // @region vulnerable
    // Root cause: both values are concatenated into the predicate, and an evaluation error becomes a
    // server error, so a conditional type error such as count('e') answers yes/no questions.
    static Element vulnerableFind(Call c, String number, String email) {
        String expr = "/crm/portal-accounts/account[number='" + number + "' and contact-email='" + email + "']";
        c.expression(expr);
        try {
            return (Element) c.xpath().evaluate(expr, c.doc(), XPathConstants.NODE);
        } catch (Exception e) {
            throw new OpError("internal", "Something went wrong on our side.");
        }
    }
    // @endregion

    // @region secure
    // Defence: $number and $email are bound, and an evaluation error is logged and answered with the
    // same message as a match or a miss.
    static Element secureFind(Call c, String number, String email) {
        String expr = "/crm/portal-accounts/account[number=$number and contact-email=$email]";
        c.expression(expr);
        try {
            Map<String, Object> vars = Map.of("number", number, "email", email);
            return (Element) c.xpath(vars).evaluate(expr, c.doc(), XPathConstants.NODE);
        } catch (Exception e) {
            Log.warn("recovery lookup failed: " + e);
            return null;
        }
    }
    // @endregion

    /** Issues a recovery code unless one is still pending; a pending code is never replaced. */
    static boolean issueCode(Element account) {
        Element recovery = Util.ensureChild(account, "recovery");
        if (pending(recovery)) {
            return false;
        }
        recovery.setAttribute("code", Util.randomCode(8));
        recovery.setAttribute("requested", Util.now());
        recovery.setAttribute("expires", Util.nowPlus(CODE_LIFETIME));
        return true;
    }

    static boolean pending(Element recovery) {
        Instant expires = Util.instant(recovery.getAttribute("expires"));
        return !recovery.getAttribute("code").isEmpty() && expires != null && Instant.now().isBefore(expires);
    }

    /** Always safe: the account is found with a bound expression and the code compared in constant time. */
    public static Map<String, Object> recover(Call c) {
        if (!c.lab().limiter().tryAcquire("portal.recover")) {
            throw new OpError("rate_limited", "Too many attempts. Try again in a few minutes.");
        }
        String number = c.str("number").trim().toUpperCase(Locale.ROOT);
        String code = c.str("code").trim().toUpperCase(Locale.ROOT);
        String newPassword = c.str("new_password");
        if (newPassword.length() < 10) {
            throw new OpError("validation", "Choose a new password of at least 10 characters.");
        }
        String expr = "/crm/portal-accounts/account[number=$number]";
        c.expression(expr);
        Element account = Xpath.element(c.doc(), expr, Map.of("number", number));
        Element recovery = Util.child(account, "recovery");
        boolean valid = account != null && recovery != null && "active".equals(account.getAttribute("status"))
                && !code.isEmpty() && pending(recovery)
                && Util.constantTimeEquals(recovery.getAttribute("code"), code);
        if (!valid) {
            throw new OpError("invalid_code", INVALID_CODE);
        }
        Util.ensureChild(account, "password-hash").setTextContent(Util.sha256Hex(newPassword));
        recovery.setAttribute("code", "");
        recovery.setAttribute("requested", "");
        recovery.setAttribute("expires", "");
        c.save();
        c.select(account.getAttribute("id"));
        c.event("recovery.completed", account.getAttribute("id"));
        Log.info("password reset completed for " + account.getAttribute("id"));
        return Map.of("account", CustomerSignIn.account(account));
    }
}
