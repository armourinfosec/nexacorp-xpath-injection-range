<?php

declare(strict_types=1);

// Engine versions, static guards over the source, region markers and the op map.

use NexaCorp\Intranet\Labs\DepartmentLookup;
use NexaCorp\Intranet\Labs\DocumentApi;
use NexaCorp\Intranet\Labs\DocumentSearch;
use NexaCorp\Intranet\Labs\ExpertSearch;
use NexaCorp\Intranet\Server;
use NexaCorp\Intranet\XPathQuote;

test('engine: PHP 8.4.27, libxml2 2.x, DOMXPath::quote() present', function (): void {
    same('8.4.27', PHP_VERSION, 'PHP version (manifest binding_version)');
    check(str_starts_with(LIBXML_DOTTED_VERSION, '2.'), 'libxml2 major version 2, got ' . LIBXML_DOTTED_VERSION);
    check(XPathQuote::available(), 'DOMXPath::quote() exists');
    check(extension_loaded('dom'), 'ext-dom loaded');
});

test('static guard: no php:function, DTD/entity/XInclude options or registered namespaces', function (): void {
    $root = dirname(__DIR__, 2);
    $files = array_merge(files_below($root . '/src'), [$root . '/public/index.php']);
    $forbidden = ['registerphpfunctions', 'registernamespace', 'libxml_noent', 'libxml_dtdload', 'libxml_dtdattr',
        'libxml_dtdvalid', 'libxml_xinclude', 'libxml_parsehuge', 'xinclude', 'libxml_disable_entity_loader',
        'schemavalidate'];
    $parsers = [];
    foreach ($files as $file) {
        foreach (token_get_all((string) file_get_contents($file)) as $token) {
            if (!is_array($token) || !in_array($token[0], [T_STRING, T_NAME_FULLY_QUALIFIED, T_NAME_QUALIFIED], true)) {
                continue;
            }
            $parts = explode('\\', $token[1]);
            $name = strtolower((string) end($parts));
            check(!in_array($name, $forbidden, true), basename($file) . ' uses ' . $token[1]);
            if (in_array($name, ['loadxml', 'load', 'loadhtml', 'simplexml_load_string', 'simplexml_load_file'], true)) {
                $parsers[] = basename($file);
            }
        }
    }
    same(['Parser.php'], array_values(array_unique($parsers)), 'files that parse XML');
});

test('region markers: one vulnerable and one secure region per lab class', function (): void {
    foreach ([DepartmentLookup::class, DocumentSearch::class, ExpertSearch::class, DocumentApi::class] as $class) {
        $file = (string) (new ReflectionClass($class))->getFileName();
        $open = null;
        $seen = [];
        foreach (file($file, FILE_IGNORE_NEW_LINES) as $number => $line) {
            $line = trim($line);
            if (preg_match('#^// @region (vulnerable|secure)$#', $line, $m) === 1) {
                check($open === null, basename($file) . ': nested region at line ' . ($number + 1));
                $open = $m[1];
                $seen[] = $m[1];
            } elseif ($line === '// @endregion') {
                check($open !== null, basename($file) . ': stray @endregion at line ' . ($number + 1));
                $open = null;
            }
        }
        same(['vulnerable', 'secure'], $seen, basename($file) . ' regions');
        same(null, $open, basename($file) . ' closes its last region');
    }
});

test('operation map matches the lab manifests', function (): void {
    same([
        'departments.lookup' => 'basic-department-lookup',
        'documents.search' => 'blind-document-search',
        'documents.release' => 'blind-document-search',
        'documents.expert_search' => 'xpath1-expert-search-axes',
        'archives.unlock' => 'xpath1-expert-search-axes',
        'api.documents_search' => 'api-document-search',
        'rest.department' => 'rest-department-field-selection',
        'rest.documents_feed' => 'rest-document-feed-cursor',
        'rest.documents_release' => 'rest-document-feed-cursor',
        'rest.documents_search' => 'rest-search-content-types',
        'soap.records_get_documents' => 'soap-records-document-array',
        'soap.records_search' => 'soap-records-cdata-filter',
        'gql.document' => 'graphql-document-metadata',
        'gql.document_metadata' => 'graphql-document-metadata',
        'gql.save_watch' => 'graphql-saved-watch-input',
        'gql.my_watches' => 'graphql-saved-watch-input',
        'gql.watch_matches' => 'graphql-saved-watch-input',
        'gql.search_documents' => 'graphql-xml-criteria-scalar',
        'rest.records_import_preview' => 'rest-vh-records-import-xml',
        'rest.archives_series' => 'rest-ins-archive-hypermedia',
        'rest.archives_index' => 'rest-ins-archive-hypermedia',
        'rest.archive_box_section' => 'rest-ins-archive-hypermedia',
        'soap.archive_check_retention' => 'soap-vh-retention-encoding',
        'soap.archive_release' => 'soap-vh-retention-encoding',
        'soap.archive_sealed_index' => 'soap-ins-sealed-records-index',
        'soap.archive_box_manifest' => 'soap-ins-sealed-records-index',
        'alerts.keyword' => 'soap-ins-records-alerts',
        'alerts.save' => 'soap-ins-records-alerts',
        'soap.archive_my_alerts' => 'soap-ins-records-alerts',
        'soap.archive_lift_hold' => 'soap-ins-records-alerts',
        'gql.validate_retention_rule' => 'graphql-vh-retention-rule-errors',
        'gql.issue_reviewer_pass' => 'graphql-ins-legal-reviewer-pass',
        'gql.review_queue' => 'graphql-ins-legal-reviewer-pass',
        'gql.document_revisions' => 'graphql-ins-revision-officer',
        'gql.revision_open' => 'graphql-ins-revision-officer',
    ], Server::operations(), 'op to lab');
});
