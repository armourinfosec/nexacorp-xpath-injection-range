package com.nexacorp.crm;

import java.util.ArrayDeque;
import java.util.Deque;
import java.util.HashMap;
import java.util.Map;
import java.util.function.LongSupplier;

/** Sliding-window attempt counter per key (10 attempts per 5 minutes for the recovery form). */
public final class RateLimiter {
    private final int maxAttempts;
    private final long windowMillis;
    private final LongSupplier clock;
    private final Map<String, Deque<Long>> attempts = new HashMap<>();

    public RateLimiter(int maxAttempts, long windowMillis) {
        this(maxAttempts, windowMillis, System::currentTimeMillis);
    }

    RateLimiter(int maxAttempts, long windowMillis, LongSupplier clock) {
        this.maxAttempts = maxAttempts;
        this.windowMillis = windowMillis;
        this.clock = clock;
    }

    /** Records an attempt; false when the key has used up its attempts in the current window. */
    public synchronized boolean tryAcquire(String key) {
        long now = clock.getAsLong();
        Deque<Long> q = attempts.computeIfAbsent(key, k -> new ArrayDeque<>());
        while (!q.isEmpty() && now - q.peekFirst() >= windowMillis) {
            q.pollFirst();
        }
        if (q.size() >= maxAttempts) {
            return false;
        }
        q.addLast(now);
        return true;
    }

    /** True when the key has used up its attempts in the current window (records nothing). */
    public synchronized boolean exhausted(String key) {
        long now = clock.getAsLong();
        Deque<Long> q = attempts.get(key);
        if (q == null) {
            return false;
        }
        while (!q.isEmpty() && now - q.peekFirst() >= windowMillis) {
            q.pollFirst();
        }
        return q.size() >= maxAttempts;
    }

    public synchronized void clear() {
        attempts.clear();
    }
}
