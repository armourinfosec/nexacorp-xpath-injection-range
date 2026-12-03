<?php

declare(strict_types=1);

namespace NexaCorp\Intranet\Labs;

use NexaCorp\Intranet\Store;

/**
 * A lab that keeps records of its own between requests (GQL-06's saved watches). The server hands it the store
 * after construction; the records live in STATE_DIR and are dropped when the lab is reset.
 */
interface Stateful
{
    public function useStore(Store $store): void;
}
