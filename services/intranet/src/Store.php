<?php

declare(strict_types=1);

namespace NexaCorp\Intranet;

use Closure;
use DOMDocument;
use DOMElement;
use RuntimeException;

/**
 * Service state. PHP shares nothing between requests, so state lives in files guarded by flock():
 *
 *  - runtime (RUNTIME_DIR, /tmp/nexacorp on a tmpfs): per-lab mode, seeded flag, seed values and last reset.
 *    A container restart empties it, so every lab comes back in the default mode with seeded=false and the
 *    reconciler seeds it again. Seed values are only ever written here.
 *  - durable (STATE_DIR, the service volume): the baseline audit journal and the records a lab keeps (GQL-06's
 *    saved watches), each replaced atomically (temp + rename).
 */
final class Store
{
    public const MODES = ['vulnerable', 'secure'];

    private const JOURNAL_FILE = 'audit-journal.xml';
    private const JOURNAL_MAX_EVENTS = 5000;

    /** @param Closure(): int $clock unix time in seconds */
    public function __construct(
        private readonly string $runtimeDir,
        private readonly string $stateDir,
        private readonly string $defaultMode,
        private readonly Closure $clock,
    ) {
    }

    public function now(): int
    {
        return ($this->clock)();
    }

    public function isoTime(?int $time = null): string
    {
        return gmdate('Y-m-d\TH:i:s\Z', $time ?? $this->now());
    }

    // ----------------------------------------------------------------------------------------- lab runtime state

    /** @return array{mode: string, seeded: bool, seed: array<string, string>, last_reset_at: ?string} */
    public function labState(string $lab): array
    {
        return $this->locked('lab-' . $lab, LOCK_SH, fn (): array => $this->readLab($lab));
    }

    public function setMode(string $lab, string $mode): void
    {
        $this->locked('lab-' . $lab, LOCK_EX, function () use ($lab, $mode): void {
            $state = $this->readLab($lab);
            $state['mode'] = $mode;
            $this->writeAtomically($this->runtimePath('labs'), $lab . '.json', $this->json($state));
        });
    }

    /** Keeps the mode, stores the new seed and marks the lab seeded. @param array<string, string> $seed */
    public function reset(string $lab, array $seed): void
    {
        $this->locked('lab-' . $lab, LOCK_EX, function () use ($lab, $seed): void {
            $state = [
                'mode' => $this->readLab($lab)['mode'],
                'seeded' => true,
                'seed' => $seed,
                'last_reset_at' => $this->isoTime(),
            ];
            $this->writeAtomically($this->runtimePath('labs'), $lab . '.json', $this->json($state));
        });
    }

    /** @return array{mode: string, seeded: bool, seed: array<string, string>, last_reset_at: ?string} */
    private function readLab(string $lab): array
    {
        $defaults = ['mode' => $this->defaultMode, 'seeded' => false, 'seed' => [], 'last_reset_at' => null];
        $raw = @file_get_contents($this->runtimePath('labs') . '/' . $lab . '.json');
        $state = is_string($raw) ? json_decode($raw, true) : null;
        if (!is_array($state)) {
            return $defaults;
        }
        $state += $defaults;
        if (!in_array($state['mode'], self::MODES, true)) {
            $state['mode'] = $this->defaultMode;
        }
        $state['seeded'] = $state['seeded'] === true;
        $state['seed'] = is_array($state['seed']) ? array_map('strval', $state['seed']) : [];
        return $state;
    }

    // ----------------------------------------------------------------------------------------- rate-limit files

    /**
     * Runs $fn with the decoded counter file of a lab and writes back what it returns.
     *
     * @template T
     * @param Closure(array<string, list<int>>): array{0: array<string, list<int>>, 1: T} $fn
     * @return T
     */
    public function withCounters(string $lab, Closure $fn): mixed
    {
        return $this->locked('limits-' . $lab, LOCK_EX, function () use ($lab, $fn): mixed {
            $raw = @file_get_contents($this->runtimePath('limits') . '/' . $lab . '.json');
            $counters = is_string($raw) ? json_decode($raw, true) : null;
            [$counters, $value] = $fn(is_array($counters) ? $counters : []);
            $this->writeAtomically($this->runtimePath('limits'), $lab . '.json', $this->json($counters));
            return $value;
        });
    }

    public function clearCounters(string $lab): void
    {
        $this->locked('limits-' . $lab, LOCK_EX, function () use ($lab): void {
            @unlink($this->runtimePath('limits') . '/' . $lab . '.json');
        });
    }

    // ----------------------------------------------------------------------------------------- audit journal

    /** @return list<array<string, string>> events appended since the last baseline reset, oldest first */
    public function journalEvents(): array
    {
        return $this->locked('journal', LOCK_SH, fn (): array => $this->readJournal());
    }

    /**
     * Appends one event built by $build (given the number of events already in the journal) and snapshots
     * the journal to STATE_DIR atomically.
     *
     * @param Closure(int): array<string, string> $build
     * @return array<string, string>
     */
    public function appendJournal(Closure $build): array
    {
        return $this->locked('journal', LOCK_EX, function () use ($build): array {
            $events = $this->readJournal();
            $event = $build(count($events));
            $events[] = $event;
            $events = array_slice($events, -self::JOURNAL_MAX_EVENTS);

            $document = new DOMDocument('1.0', 'UTF-8');
            $document->formatOutput = true;
            $root = $document->appendChild($document->createElement('audit-journal'));
            foreach ($events as $attributes) {
                $element = $root->appendChild($document->createElement('event'));
                foreach ($attributes as $name => $value) {
                    $element->setAttribute($name, $value);
                }
            }
            $this->writeAtomically($this->stateDir, self::JOURNAL_FILE, (string) $document->saveXML());
            return $event;
        });
    }

    public function clearJournal(): void
    {
        $this->locked('journal', LOCK_EX, function (): void {
            $path = $this->stateDir . '/' . self::JOURNAL_FILE;
            if (is_file($path) && !unlink($path)) {
                throw new RuntimeException('Cannot clear the audit journal.');
            }
        });
    }

    /** @return list<array<string, string>> */
    private function readJournal(): array
    {
        $path = $this->stateDir . '/' . self::JOURNAL_FILE;
        if (!is_file($path)) {
            return [];
        }
        $events = [];
        foreach (Parser::parseFile($path)->documentElement->childNodes as $node) {
            if ($node instanceof DOMElement && $node->nodeName === 'event') {
                $event = [];
                foreach ($node->attributes as $attribute) {
                    $event[$attribute->name] = $attribute->value;
                }
                $events[] = $event;
            }
        }
        return $events;
    }

    // ----------------------------------------------------------------------------------------- lab records

    /**
     * A lab's own records (STATE_DIR/lab-<id>.xml): what learners create through the lab, such as saved watches.
     * Never a seeded value; dropped when the lab is reset.
     */
    public function labRecords(string $lab): ?DOMDocument
    {
        return $this->locked('records-' . $lab, LOCK_SH, fn (): ?DOMDocument => $this->readRecords($lab));
    }

    /**
     * Runs $fn with the lab's records (null when there are none yet) and writes back the document it returns.
     *
     * @template T
     * @param Closure(?DOMDocument): array{0: DOMDocument, 1: T} $fn
     * @return T
     */
    public function updateLabRecords(string $lab, Closure $fn): mixed
    {
        return $this->locked('records-' . $lab, LOCK_EX, function () use ($lab, $fn): mixed {
            [$document, $value] = $fn($this->readRecords($lab));
            $this->writeAtomically($this->stateDir, self::recordsFile($lab), (string) $document->saveXML());
            return $value;
        });
    }

    public function clearLabRecords(string $lab): void
    {
        $this->locked('records-' . $lab, LOCK_EX, function () use ($lab): void {
            $path = $this->stateDir . '/' . self::recordsFile($lab);
            if (is_file($path) && !unlink($path)) {
                throw new RuntimeException('Cannot clear the records of ' . $lab);
            }
        });
    }

    private function readRecords(string $lab): ?DOMDocument
    {
        $path = $this->stateDir . '/' . self::recordsFile($lab);
        return is_file($path) ? Parser::parseFile($path) : null;
    }

    private static function recordsFile(string $lab): string
    {
        return 'lab-' . $lab . '.xml';
    }

    // ----------------------------------------------------------------------------------------- files

    /**
     * @template T
     * @param Closure(): T $fn
     * @return T
     */
    private function locked(string $name, int $operation, Closure $fn): mixed
    {
        $handle = fopen($this->runtimePath('locks') . '/' . $name . '.lock', 'c');
        if ($handle === false) {
            throw new RuntimeException('Cannot open lock ' . $name);
        }
        try {
            if (!flock($handle, $operation)) {
                throw new RuntimeException('Cannot lock ' . $name);
            }
            return $fn();
        } finally {
            flock($handle, LOCK_UN);
            fclose($handle);
        }
    }

    private function runtimePath(string $sub): string
    {
        $path = $this->runtimeDir . '/' . $sub;
        if (!is_dir($path) && !@mkdir($path, 0700, true) && !is_dir($path)) {
            throw new RuntimeException('Cannot create ' . $path);
        }
        return $path;
    }

    private function writeAtomically(string $directory, string $name, string $content): void
    {
        $temp = @tempnam($directory, '.' . $name . '.');
        if ($temp === false || dirname($temp) !== rtrim($directory, '/')) {
            if ($temp !== false) {
                @unlink($temp);
            }
            throw new RuntimeException('Cannot write to ' . $directory);
        }
        if (file_put_contents($temp, $content) !== strlen($content) || !rename($temp, $directory . '/' . $name)) {
            @unlink($temp);
            throw new RuntimeException('Cannot write ' . $directory . '/' . $name);
        }
    }

    private function json(mixed $value): string
    {
        return json_encode($value, JSON_UNESCAPED_SLASHES | JSON_UNESCAPED_UNICODE | JSON_THROW_ON_ERROR);
    }
}
