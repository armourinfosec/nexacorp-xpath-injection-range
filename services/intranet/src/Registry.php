<?php

declare(strict_types=1);

namespace NexaCorp\Intranet;

use DOMElement;
use DOMNode;

/** Reading and rendering <registry> documents and archives with DOM calls (no expressions built here). */
final class Registry
{
    /** Clearance order: public < internal < confidential < restricted. */
    public const CLEARANCE = ['public' => 0, 'internal' => 1, 'confidential' => 2, 'restricted' => 3];

    public const MAX_RESULTS = 50;

    /** An unknown or missing clearance gets the least access. */
    public static function clearance(mixed $value): string
    {
        return is_string($value) && isset(self::CLEARANCE[$value]) ? $value : 'public';
    }

    public static function cleared(DOMElement $document, string $clearance): bool
    {
        $level = self::CLEARANCE[$document->getAttribute('classification')] ?? PHP_INT_MAX;
        return $level <= (self::CLEARANCE[$clearance] ?? 0);
    }

    public static function child(DOMElement $parent, string $name): ?DOMElement
    {
        foreach ($parent->childNodes as $node) {
            if ($node instanceof DOMElement && $node->nodeName === $name) {
                return $node;
            }
        }
        return null;
    }

    /** @return list<DOMElement> */
    public static function children(DOMElement $parent, string $name): array
    {
        $found = [];
        foreach ($parent->childNodes as $node) {
            if ($node instanceof DOMElement && $node->nodeName === $name) {
                $found[] = $node;
            }
        }
        return $found;
    }

    public static function text(DOMElement $parent, string $name): string
    {
        return trim(self::child($parent, $name)?->textContent ?? '');
    }

    /**
     * @param iterable<DOMNode> $nodes
     */
    public static function byId(iterable $nodes, string $id): ?DOMElement
    {
        foreach ($nodes as $node) {
            if ($node instanceof DOMElement && $node->getAttribute('id') === $id) {
                return $node;
            }
        }
        return null;
    }

    /** @return array<string, mixed> */
    public static function summary(DOMElement $document): array
    {
        return [
            'id' => $document->getAttribute('id'),
            'title' => self::text($document, 'title'),
            'type' => self::text($document, 'type'),
            'version' => (int) self::text($document, 'version'),
            'owner' => self::text($document, 'owner'),
            'department' => self::text($document, 'department'),
            'updated' => self::text($document, 'updated'),
            'classification' => $document->getAttribute('classification'),
        ];
    }

    /** @return array<string, mixed> */
    public static function full(DOMElement $document): array
    {
        return self::summary($document) + [
            'summary' => self::text($document, 'summary'),
            'keywords' => self::text($document, 'keywords'),
        ];
    }

    /**
     * Newest first (then by id), without duplicates or non-document nodes.
     *
     * @param iterable<DOMNode> $nodes
     * @return list<DOMElement>
     */
    public static function newestFirst(iterable $nodes): array
    {
        $documents = [];
        foreach ($nodes as $node) {
            if ($node instanceof DOMElement && $node->nodeName === 'document') {
                $documents[$node->getAttribute('id')] = $node;
            }
        }
        $documents = array_values($documents);
        usort($documents, static fn (DOMElement $a, DOMElement $b): int =>
            [self::text($b, 'updated'), $a->getAttribute('id')] <=> [self::text($a, 'updated'), $b->getAttribute('id')]);
        return $documents;
    }

    /**
     * The search result list: documents above the caller's clearance removed, newest first, at most 50.
     *
     * @param iterable<DOMNode> $nodes
     * @return list<array<string, mixed>>
     */
    public static function listing(iterable $nodes, string $clearance): array
    {
        $visible = array_filter(self::newestFirst($nodes), static fn (DOMElement $d): bool => self::cleared($d, $clearance));
        return array_map([self::class, 'summary'], array_slice(array_values($visible), 0, self::MAX_RESULTS));
    }

    /** @return array<string, mixed> */
    public static function archive(DOMElement $archive, bool $withItems): array
    {
        $items = self::children($archive, 'item');
        $data = [
            'id' => $archive->getAttribute('id'),
            'matter' => $archive->getAttribute('matter'),
            'custodian' => $archive->getAttribute('custodian'),
            'created' => $archive->getAttribute('created'),
        ];
        if ($withItems) {
            $data['items'] = array_map(static fn (DOMElement $item): array =>
                ['doc' => $item->getAttribute('doc'), 'title' => trim($item->textContent)], $items);
        } else {
            $data['item_count'] = count($items);
        }
        return $data;
    }
}
