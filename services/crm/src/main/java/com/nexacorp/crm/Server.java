package com.nexacorp.crm;

import com.sun.net.httpserver.HttpExchange;
import com.sun.net.httpserver.HttpServer;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.InetSocketAddress;
import java.net.Socket;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/** The crm data service: HTTP on port 8700 (com.sun.net.httpserver, 16 worker threads). */
public final class Server {
    public static final int PORT = 8700;
    public static final int MAX_BODY_BYTES = 64 * 1024;
    static final String SERVICE_KEY_HEADER = "X-NexaCorp-Service-Key";
    static final String CONTROL_KEY_HEADER = "X-NexaCorp-Control-Key";

    private final Config config;
    private final LabStore store;
    private final Operations operations;
    private final DataQueries data;
    private HttpServer http;
    private ExecutorService workers;

    public Server(Config config, LabStore store) {
        this.config = config;
        this.store = store;
        this.operations = new Operations(store);
        this.data = new DataQueries(store);
    }

    public static void main(String[] args) throws Exception {
        Config config = Config.fromEnv(System.getenv());
        if (config.serviceKey().isEmpty() || config.controlKey().isEmpty()) {
            Log.warn("SERVICE_KEY or CONTROL_KEY is not set: authenticated endpoints will refuse every request");
        }
        LabStore store = new LabStore(config);
        Scheduler scheduler = new Scheduler(store);
        scheduler.start(Scheduler.PERIOD_MILLIS);
        Server server = new Server(config, store);
        int port = server.start("0.0.0.0", PORT);
        Log.info("listening on " + port + " (java " + System.getProperty("java.version") + ", "
                + Xpath.implementation() + ", default mode " + config.defaultMode() + ")");
        Runtime.getRuntime().addShutdownHook(new Thread(() -> {
            scheduler.close();
            server.stop();
        }, "shutdown"));
    }

    /** Starts listening; returns the bound port (useful with port 0 in tests). */
    public int start(String host, int port) throws IOException {
        http = HttpServer.create(new InetSocketAddress(host, port), 64);
        workers = Executors.newFixedThreadPool(16, r -> {
            Thread t = new Thread(r, "http-worker");
            t.setDaemon(false);
            return t;
        });
        http.setExecutor(workers);
        http.createContext("/", this::handle);
        http.start();
        return http.getAddress().getPort();
    }

    public void stop() {
        if (http != null) {
            http.stop(0);
            workers.shutdownNow();
        }
    }

    // ------------------------------------------------------------------------------------------ routing

    record Reply(int status, Object body) {
    }

    private void handle(HttpExchange ex) {
        try {
            Reply reply;
            try {
                reply = route(ex);
            } catch (BodyTooLarge e) {
                reply = error(413, "bad_request", "Request body too large.");
            } catch (Exception e) {
                Log.error("request failed", e);
                reply = error(500, "internal", "Something went wrong on our side.");
            }
            byte[] bytes = Json.write(reply.body()).getBytes(StandardCharsets.UTF_8);
            ex.getResponseHeaders().set("Content-Type", "application/json; charset=utf-8");
            ex.getResponseHeaders().set("Cache-Control", "no-store");
            ex.getResponseHeaders().set("X-Content-Type-Options", "nosniff");
            ex.sendResponseHeaders(reply.status(), bytes.length);
            try (OutputStream out = ex.getResponseBody()) {
                out.write(bytes);
            }
        } catch (IOException e) {
            Log.warn("response not sent: " + e.getMessage());
        } finally {
            ex.close();
        }
    }

    private Reply route(HttpExchange ex) throws IOException, BodyTooLarge {
        String method = ex.getRequestMethod();
        String path = ex.getRequestURI().getPath();
        if (path.equals("/healthz")) {
            return method.equals("GET") ? new Reply(200, health()) : notAllowed();
        }
        if (path.startsWith("/v1/ops/")) {
            if (!authorized(ex, SERVICE_KEY_HEADER, config.serviceKey())) {
                return unauthorized();
            }
            String op = path.substring("/v1/ops/".length());
            if (!operations.exists(op)) {
                return error(404, "not_found", "Unknown operation.");
            }
            if (!method.equals("POST")) {
                return notAllowed();
            }
            Map<String, Object> body = jsonBody(ex);
            return body == null ? badJson() : new Reply(200, operations.run(op, body));
        }
        if (path.startsWith("/v1/data/")) {
            if (!authorized(ex, SERVICE_KEY_HEADER, config.serviceKey())) {
                return unauthorized();
            }
            String query = path.substring("/v1/data/".length());
            if (!data.exists(query)) {
                return error(404, "not_found", "Unknown query.");
            }
            if (!method.equals("POST")) {
                return notAllowed();
            }
            Map<String, Object> body = jsonBody(ex);
            return body == null ? badJson() : new Reply(200, data.run(query, body));
        }
        if (path.startsWith("/v1/control/")) {
            if (!authorized(ex, CONTROL_KEY_HEADER, config.controlKey())) {
                return unauthorized();
            }
            return control(ex, method, path.substring("/v1/control/".length()));
        }
        return error(404, "not_found", "Not found.");
    }

    private Reply control(HttpExchange ex, String method, String path) throws IOException, BodyTooLarge {
        if (path.equals("status")) {
            if (!method.equals("GET")) {
                return notAllowed();
            }
            Map<String, Object> m = new LinkedHashMap<>();
            m.put("service", "crm");
            m.put("labs", store.status());
            return new Reply(200, m);
        }
        if (path.equals("info")) {
            return method.equals("GET") ? new Reply(200, info()) : notAllowed();
        }
        if (path.equals("baseline/reset")) {
            if (!method.equals("POST")) {
                return notAllowed();
            }
            store.resetBaseline();
            return new Reply(200, Map.of("ok", true));
        }
        if (path.startsWith("labs/")) {
            String[] parts = path.substring("labs/".length()).split("/", -1);
            if (parts.length != 2 || store.lab(parts[0]) == null
                    || !(parts[1].equals("reset") || parts[1].equals("mode"))) {
                return error(404, "not_found", "Unknown lab.");
            }
            if (!method.equals("POST")) {
                return notAllowed();
            }
            Map<String, Object> body = jsonBody(ex);
            if (body == null) {
                return badJson();
            }
            String lab = parts[0];
            if (parts[1].equals("mode")) {
                Object mode = body.get("mode");
                if (!Config.VULNERABLE.equals(mode) && !Config.SECURE.equals(mode)) {
                    return error(400, "bad_request", "mode must be vulnerable or secure.");
                }
                store.setMode(lab, (String) mode);
                Map<String, Object> m = new LinkedHashMap<>();
                m.put("ok", true);
                m.put("mode", mode);
                return new Reply(200, m);
            }
            Map<String, String> seed = new LinkedHashMap<>();
            Object raw = body.get("seed");
            if (raw instanceof Map<?, ?> map) {
                for (Map.Entry<?, ?> e : map.entrySet()) {
                    if (e.getValue() instanceof String s) {
                        seed.put(String.valueOf(e.getKey()), s);
                    }
                }
            } else if (raw != null) {
                return error(400, "bad_request", "seed must be an object.");
            }
            String problem = store.checkSeed(lab, seed);
            if (problem != null) {
                return error(400, "bad_request", problem);
            }
            store.reset(lab, seed, Boolean.TRUE.equals(body.get("keep_state")));
            return new Reply(200, Map.of("ok", true));
        }
        return error(404, "not_found", "Not found.");
    }

    // ------------------------------------------------------------------------------------------ self-report

    static Map<String, Object> health() {
        Map<String, Object> m = new LinkedHashMap<>();
        m.put("ok", true);
        m.put("service", "crm");
        m.put("engine", "JDK JAXP");
        m.put("engine_version", System.getProperty("java.version"));
        m.put("binding", "javax.xml.xpath");
        m.put("binding_version", Xpath.implementation());
        m.put("xpath_version", "1.0");
        return m;
    }

    static Map<String, Object> info() {
        Map<String, Object> m = new LinkedHashMap<>();
        m.put("service", "crm");
        m.put("engine", "JDK JAXP");
        m.put("engine_version", System.getProperty("java.version"));
        m.put("binding", "javax.xml.xpath");
        m.put("binding_version", Xpath.implementation());
        m.put("xpath_version", "1.0");
        m.put("variable_binding", true);
        m.put("parser", XmlParser.settings());
        Map<String, Object> process = new LinkedHashMap<>();
        process.put("uid", uid());
        process.put("user", System.getProperty("user.name"));
        process.put("read_only_root", readOnlyRoot());
        process.put("egress", egress());
        m.put("process", process);
        return m;
    }

    /** The real uid from /proc/self/status (the image has no passwd entry for 10001). */
    static long uid() {
        try {
            for (String line : Files.readAllLines(Path.of("/proc/self/status"))) {
                if (line.startsWith("Uid:")) {
                    return Long.parseLong(line.substring(4).trim().split("\\s+")[0]);
                }
            }
        } catch (IOException | RuntimeException e) {
            Log.warn("uid unavailable: " + e.getMessage());
        }
        return -1;
    }

    static boolean readOnlyRoot() {
        Path probe = Path.of("/probe-" + ProcessHandle.current().pid());
        try {
            Files.createFile(probe);
            Files.deleteIfExists(probe);
            return false;
        } catch (IOException e) {
            return true;
        }
    }

    static boolean egress() {
        try (Socket s = new Socket()) {
            s.connect(new InetSocketAddress("1.1.1.1", 443), 1000);
            return true;
        } catch (IOException e) {
            return false;
        }
    }

    // ------------------------------------------------------------------------------------------ helpers

    private static final class BodyTooLarge extends Exception {
        private static final long serialVersionUID = 1L;

        BodyTooLarge() {
            super(null, null, false, false);
        }
    }

    private static boolean authorized(HttpExchange ex, String header, String expected) {
        String given = ex.getRequestHeaders().getFirst(header);
        return expected != null && !expected.isEmpty() && given != null && Util.constantTimeEquals(given, expected);
    }

    /** The JSON object body, or null when it is not a JSON object. */
    private static Map<String, Object> jsonBody(HttpExchange ex) throws IOException, BodyTooLarge {
        String length = ex.getRequestHeaders().getFirst("Content-Length");
        if (length != null) {
            try {
                if (Long.parseLong(length.trim()) > MAX_BODY_BYTES) {
                    throw new BodyTooLarge();
                }
            } catch (NumberFormatException e) {
                return null;
            }
        }
        ByteArrayOutputStream buf = new ByteArrayOutputStream();
        try (InputStream in = ex.getRequestBody()) {
            byte[] chunk = new byte[8192];
            int n;
            while ((n = in.read(chunk)) != -1) {
                buf.write(chunk, 0, n);
                if (buf.size() > MAX_BODY_BYTES) {
                    throw new BodyTooLarge();
                }
            }
        }
        String text = buf.toString(StandardCharsets.UTF_8);
        if (text.isBlank()) {
            return new LinkedHashMap<>();
        }
        try {
            Object value = Json.parse(text);
            return value instanceof Map<?, ?> ? Operations.asMap(value) : null;
        } catch (Json.ParseException e) {
            return null;
        }
    }

    private static Reply error(int status, String kind, String message) {
        Map<String, Object> err = new LinkedHashMap<>();
        err.put("kind", kind);
        err.put("message", message);
        Map<String, Object> m = new LinkedHashMap<>();
        m.put("ok", false);
        m.put("error", err);
        return new Reply(status, m);
    }

    private static Reply unauthorized() {
        Map<String, Object> m = new LinkedHashMap<>();
        m.put("ok", false);
        m.put("error", Map.of("kind", "unauthorized"));
        return new Reply(401, m);
    }

    private static Reply notAllowed() {
        return error(405, "bad_request", "Method not allowed.");
    }

    private static Reply badJson() {
        return error(400, "bad_request", "The request body must be a JSON object.");
    }
}
