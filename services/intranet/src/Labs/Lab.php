<?php

declare(strict_types=1);

namespace NexaCorp\Intranet\Labs;

use DOMDocument;
use NexaCorp\Intranet\Result;

/**
 * One feature of the intranet with its own dataset. Each implementing class also declares:
 *   ID (lab id), DATASET (file under LABS_DIR/<id>/data), OPS (operation names), SEED (per-reset value names).
 */
interface Lab
{
    /** $document is a private copy of the pristine dataset with the current seed already applied. */
    public function __construct(DOMDocument $document);

    /** Writes the per-reset values into the in-memory dataset with DOM calls. @param array<string, string> $seed */
    public static function applySeed(DOMDocument $document, array $seed): void;

    /** @param array<string, string> $params $mode is "vulnerable" or "secure" */
    public function run(string $op, array $params, string $mode): Result;
}
