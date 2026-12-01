<?php

declare(strict_types=1);

namespace NexaCorp\Intranet;

use RuntimeException;

/** An XML document the hardened parser refused. $reason is one of the Parser::REJECT_* values. */
final class XmlRejected extends RuntimeException
{
    public function __construct(public readonly string $reason, string $message)
    {
        parent::__construct($message);
    }
}
