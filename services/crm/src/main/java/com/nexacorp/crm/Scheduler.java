package com.nexacorp.crm;

import com.nexacorp.crm.labs.ReportBuilder;
import java.util.Map;
import java.util.concurrent.Executors;
import java.util.concurrent.ScheduledExecutorService;
import java.util.concurrent.TimeUnit;

/** Background job that executes queued report runs of the report builder every two seconds. */
public final class Scheduler implements AutoCloseable {
    public static final long PERIOD_MILLIS = 2000;

    private final LabStore store;
    private ScheduledExecutorService executor;

    public Scheduler(LabStore store) {
        this.store = store;
    }

    public synchronized void start(long periodMillis) {
        if (executor != null) {
            return;
        }
        executor = Executors.newSingleThreadScheduledExecutor(r -> {
            Thread t = new Thread(r, "report-scheduler");
            t.setDaemon(true);
            return t;
        });
        executor.scheduleWithFixedDelay(this::tick, periodMillis, periodMillis, TimeUnit.MILLISECONDS);
    }

    private void tick() {
        try {
            int n = runOnce();
            if (n > 0) {
                Log.info("scheduler executed " + n + " report run(s)");
            }
        } catch (RuntimeException e) {
            Log.error("scheduler run failed", e);
        }
    }

    /** Executes the queued runs now, in the lab's current mode. Returns how many ran. */
    public int runOnce() {
        LabStore.Lab lab = store.lab(LabStore.REPORT_BUILDER);
        lab.lock().lock();
        try {
            return ReportBuilder.executeQueued(new Call("reports.execute", store, lab, Map.of(), null));
        } finally {
            lab.lock().unlock();
        }
    }

    @Override
    public synchronized void close() {
        if (executor != null) {
            executor.shutdownNow();
            executor = null;
        }
    }
}
