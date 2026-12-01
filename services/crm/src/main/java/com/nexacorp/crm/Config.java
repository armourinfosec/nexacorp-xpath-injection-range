package com.nexacorp.crm;

import java.nio.file.Path;
import java.util.Map;

/** Service settings, read from the environment set by docker compose. */
public record Config(String serviceKey, String controlKey, String labAccountPassword, String defaultMode,
                     Path dataDir, Path labsDir, Path stateDir) {

    public static final String VULNERABLE = "vulnerable";
    public static final String SECURE = "secure";

    public Config {
        defaultMode = SECURE.equals(defaultMode) ? SECURE : VULNERABLE;
        labAccountPassword = labAccountPassword == null || labAccountPassword.isEmpty()
                ? "NexaCorp!2026" : labAccountPassword;
    }

    public static Config fromEnv(Map<String, String> env) {
        return new Config(
                env.getOrDefault("SERVICE_KEY", ""),
                env.getOrDefault("CONTROL_KEY", ""),
                env.get("LAB_ACCOUNT_PASSWORD"),
                env.getOrDefault("NEXACORP_DEFAULT_MODE", VULNERABLE),
                Path.of(env.getOrDefault("DATA_DIR", "/opt/nexacorp/data")),
                Path.of(env.getOrDefault("LABS_DIR", "/opt/nexacorp/labs")),
                Path.of(env.getOrDefault("STATE_DIR", "/var/lib/nexacorp/state")));
    }
}
