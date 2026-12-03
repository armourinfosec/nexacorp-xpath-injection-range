<?php

declare(strict_types=1);

namespace NexaCorp\Intranet;

use Closure;
use JsonException;
use NexaCorp\Intranet\Labs\ArchiveBoxes;
use NexaCorp\Intranet\Labs\CriteriaSearch;
use NexaCorp\Intranet\Labs\DepartmentFields;
use NexaCorp\Intranet\Labs\DepartmentLookup;
use NexaCorp\Intranet\Labs\DocumentFeed;
use NexaCorp\Intranet\Labs\DocumentApi;
use NexaCorp\Intranet\Labs\DocumentMetadata;
use NexaCorp\Intranet\Labs\DocumentSearch;
use NexaCorp\Intranet\Labs\ExpertSearch;
use NexaCorp\Intranet\Labs\LegalReview;
use NexaCorp\Intranet\Labs\RecordsCdataSearch;
use NexaCorp\Intranet\Labs\RecordsDocumentArray;
use NexaCorp\Intranet\Labs\RecordAlerts;
use NexaCorp\Intranet\Labs\RecordsImportPreview;
use NexaCorp\Intranet\Labs\RetentionCheck;
use NexaCorp\Intranet\Labs\RetentionRules;
use NexaCorp\Intranet\Labs\RevisionHistory;
use NexaCorp\Intranet\Labs\SavedWatches;
use NexaCorp\Intranet\Labs\SealedBoxes;
use NexaCorp\Intranet\Labs\SearchContentTypes;
use NexaCorp\Intranet\Labs\Lab;
use NexaCorp\Intranet\Labs\Stateful;
use Throwable;

/**
 * The intranet data service's HTTP contract (services/README.md §1): health, operations, baseline data and the
 * control API. handle() is transport-free, so public/index.php and the tests drive the same code.
 */
final class Server
{
    public const SERVICE = 'intranet';
    public const MAX_BODY_BYTES = 65536;
    public const MAX_PARAM_CHARS = 512;

    /** @var array<string, class-string<Lab>> lab id → implementation */
    public const LABS = [
        DepartmentLookup::ID => DepartmentLookup::class,
        DocumentSearch::ID => DocumentSearch::class,
        ExpertSearch::ID => ExpertSearch::class,
        DocumentApi::ID => DocumentApi::class,
        // API labs (PLAN §13)
        DepartmentFields::ID => DepartmentFields::class,
        DocumentFeed::ID => DocumentFeed::class,
        SearchContentTypes::ID => SearchContentTypes::class,
        RecordsDocumentArray::ID => RecordsDocumentArray::class,
        RecordsCdataSearch::ID => RecordsCdataSearch::class,
        DocumentMetadata::ID => DocumentMetadata::class,
        SavedWatches::ID => SavedWatches::class,
        CriteriaSearch::ID => CriteriaSearch::class,
        // Very Hard and Insane API labs (PLAN §14)
        RecordsImportPreview::ID => RecordsImportPreview::class,
        ArchiveBoxes::ID => ArchiveBoxes::class,
        RetentionCheck::ID => RetentionCheck::class,
        SealedBoxes::ID => SealedBoxes::class,
        RecordAlerts::ID => RecordAlerts::class,
        RetentionRules::ID => RetentionRules::class,
        LegalReview::ID => LegalReview::class,
        RevisionHistory::ID => RevisionHistory::class,
    ];

    /** Forms limited to 10 attempts per 5 minutes per lab, in both modes. */
    public const RATE_LIMITED = ['documents.release', 'archives.unlock', 'rest.documents_release',
        'soap.archive_release', 'soap.archive_lift_hold', 'gql.issue_reviewer_pass', 'gql.revision_open'];

    /** Operations that act for the signed-in employee: the actor's id is passed to the lab as `actor`. */
    private const ACTOR_OPS = ['alerts.keyword', 'alerts.save', 'soap.archive_my_alerts'];

    /** Parameters allowed past 512 characters (the XML parser caps them at 64 KB). */
    private const LONG_PARAMS = ['api.documents_search' => ['body'], 'rest.documents_search' => ['body'],
        'rest.documents_feed' => ['cursor'], 'rest.documents_release' => ['body'],
        'rest.records_import_preview' => ['body'],
        'soap.records_get_documents' => ['envelope'], 'soap.records_search' => ['envelope'],
        'soap.archive_check_retention' => ['envelope'], 'soap.archive_release' => ['envelope'],
        'soap.archive_sealed_index' => ['envelope'], 'soap.archive_box_manifest' => ['envelope'],
        'soap.archive_my_alerts' => ['envelope'], 'soap.archive_lift_hold' => ['envelope'],
        'gql.document' => GraphQL::JSON_PARAMS, 'gql.document_metadata' => GraphQL::JSON_PARAMS,
        'gql.save_watch' => GraphQL::JSON_PARAMS, 'gql.my_watches' => GraphQL::JSON_PARAMS,
        'gql.watch_matches' => GraphQL::JSON_PARAMS, 'gql.search_documents' => GraphQL::JSON_PARAMS,
        'gql.validate_retention_rule' => GraphQL::JSON_PARAMS, 'gql.issue_reviewer_pass' => GraphQL::JSON_PARAMS,
        'gql.review_queue' => GraphQL::JSON_PARAMS, 'gql.document_revisions' => GraphQL::JSON_PARAMS,
        'gql.revision_open' => GraphQL::JSON_PARAMS];

    private const SERVICE_KEY_HEADER = 'x-nexacorp-service-key';
    private const CONTROL_KEY_HEADER = 'x-nexacorp-control-key';

    private readonly Store $store;
    private readonly RateLimiter $limiter;

    /**
     * @param array{service_key: string, control_key: string, default_mode: string, data_dir: string,
     *              labs_dir: string, state_dir: string, runtime_dir: string, clock?: Closure(): int} $config
     */
    public function __construct(private readonly array $config)
    {
        Parser::harden();
        $mode = in_array($config['default_mode'], Store::MODES, true) ? $config['default_mode'] : 'vulnerable';
        $clock = $config['clock'] ?? static fn (): int => time();
        $this->store = new Store($config['runtime_dir'], $config['state_dir'], $mode, $clock);
        $this->limiter = new RateLimiter($this->store);
    }

    public static function fromEnvironment(): self
    {
        $env = static fn (string $name, string $default): string =>
            is_string(getenv($name)) && getenv($name) !== '' ? (string) getenv($name) : $default;
        return new self([
            'service_key' => $env('SERVICE_KEY', ''),
            'control_key' => $env('CONTROL_KEY', ''),
            'default_mode' => $env('NEXACORP_DEFAULT_MODE', 'vulnerable'),
            'data_dir' => $env('DATA_DIR', '/opt/nexacorp/data'),
            'labs_dir' => $env('LABS_DIR', '/opt/nexacorp/labs'),
            'state_dir' => $env('STATE_DIR', '/var/lib/nexacorp/state'),
            'runtime_dir' => $env('RUNTIME_DIR', '/tmp/nexacorp'),
        ]);
    }

    /** @return array<string, string> operation → lab id (checked against the lab manifests by the e2e suite) */
    public static function operations(): array
    {
        $map = [];
        foreach (self::LABS as $lab => $class) {
            foreach ($class::OPS as $op) {
                $map[$op] = $lab;
            }
        }
        return $map;
    }

    /** @return array{0: int, 1: array<string, mixed>} the reply to a body over 64 KB */
    public static function tooLarge(): array
    {
        return self::failure(413, 'bad_request', 'The request is too large.');
    }

    public static function encode(mixed $payload): string
    {
        return (string) json_encode($payload,
            JSON_UNESCAPED_SLASHES | JSON_UNESCAPED_UNICODE | JSON_INVALID_UTF8_SUBSTITUTE | JSON_PARTIAL_OUTPUT_ON_ERROR);
    }

    /**
     * @param array<string, string> $headers names in lower case
     * @return array{0: int, 1: array<string, mixed>} HTTP status and JSON payload
     */
    public function handle(string $method, string $path, array $headers, string $body): array
    {
        try {
            return $this->route(strtoupper($method), $path, $headers, $body);
        } catch (Throwable $failure) {
            $incident = bin2hex(random_bytes(6));
            error_log(sprintf('intranet incident %s: %s: %s at %s:%d', $incident, $failure::class,
                $failure->getMessage(), $failure->getFile(), $failure->getLine()));
            return [500, ['ok' => false, 'error' => ['kind' => 'internal',
                'message' => 'The service could not complete the request.', 'incident' => $incident]]];
        } finally {
            libxml_clear_errors();
        }
    }

    /** @param array<string, string> $headers @return array{0: int, 1: array<string, mixed>} */
    private function route(string $method, string $path, array $headers, string $body): array
    {
        if (strlen($body) > self::MAX_BODY_BYTES) {
            return self::tooLarge();
        }
        if ($path === '/healthz') {
            return $method === 'GET' ? [200, ['ok' => true] + self::engine()] : self::methodNotAllowed();
        }
        if (preg_match('#^/v1/(ops|data)/([A-Za-z0-9_.-]{1,64})$#', $path, $match) === 1) {
            if (!$this->authorised($headers, self::SERVICE_KEY_HEADER, $this->config['service_key'])) {
                return self::failure(401, 'unauthorized');
            }
            if ($method !== 'POST') {
                return self::methodNotAllowed();
            }
            return $match[1] === 'ops' ? $this->operation($match[2], $body) : $this->data($match[2], $body);
        }
        if (str_starts_with($path, '/v1/control/')) {
            if (!$this->authorised($headers, self::CONTROL_KEY_HEADER, $this->config['control_key'])) {
                return self::failure(401, 'unauthorized');
            }
            return $this->control($method, substr($path, strlen('/v1/control/')), $body);
        }
        return self::failure(404, 'not_found', 'Not found.');
    }

    // ------------------------------------------------------------------------------------------ operations

    /** @return array{0: int, 1: array<string, mixed>} */
    private function operation(string $op, string $body): array
    {
        $lab = self::operations()[$op] ?? null;
        if ($lab === null) {
            return self::failure(404, 'not_found', 'Unknown operation.');
        }
        $request = self::decode($body);
        if ($request === null) {
            return self::failure(400, 'bad_request', 'The request body must be a JSON object.');
        }
        $state = $this->store->labState($lab);
        $started = hrtime(true);

        $raw = $request['params'] ?? [];
        if (str_starts_with($op, GraphQL::PREFIX)) {
            $raw = GraphQL::params($raw, $request['actor'] ?? null);
        } elseif (in_array($op, self::ACTOR_OPS, true) && is_array($raw) && ($raw === [] || !array_is_list($raw))) {
            $actor = $request['actor'] ?? null;
            $raw['actor'] = is_array($actor) && is_string($actor['id'] ?? null) ? $actor['id'] : '';
        }
        $params = self::params($raw, self::LONG_PARAMS[$op] ?? []);
        if ($params instanceof Result) {
            $result = $params;
        } elseif (in_array($op, self::RATE_LIMITED, true) && !$this->limiter->attempt($lab, $op)) {
            $result = Result::error('rate_limited', 'Too many attempts. Try again in a few minutes.');
        } else {
            $result = $this->lab($lab, $state['seed'])->run($op, $params, $state['mode']);
        }

        $meta = [
            'op' => $op,
            'mode' => $state['mode'],
            'selected' => $result->selected,
            'count' => count($result->selected),
            'elapsed_ms' => (int) round((hrtime(true) - $started) / 1e6),
            'error_kind' => $result->errorKind,
            'expression' => $result->expression,
            'event' => $result->event,
        ];
        if ($result->ok) {
            return [200, ['ok' => true, 'result' => $result->result, 'meta' => $meta]];
        }
        $error = ['kind' => $result->errorKind, 'message' => $result->message];
        if ($result->detail !== null) {
            $error['detail'] = $result->detail;
        }
        return [200, ['ok' => false, 'error' => $error, 'meta' => $meta]];
    }

    /** A private copy of the lab's pristine dataset with the current seed written in through DOM calls. */
    private function lab(string $lab, array $seed): Lab
    {
        $class = self::LABS[$lab];
        $document = Parser::parseFile($this->config['labs_dir'] . '/' . $lab . '/data/' . $class::DATASET);
        $class::applySeed($document, $seed);
        $instance = new $class($document);
        if ($instance instanceof Stateful) {
            $instance->useStore($this->store);
        }
        return $instance;
    }

    // ------------------------------------------------------------------------------------------ baseline data

    /** @return array{0: int, 1: array<string, mixed>} */
    private function data(string $query, string $body): array
    {
        if (!in_array($query, Data::QUERIES, true)) {
            return self::failure(404, 'not_found', 'Unknown query.');
        }
        $request = self::decode($body);
        if ($request === null) {
            return self::failure(400, 'bad_request', 'The request body must be a JSON object.');
        }
        $raw = is_array($request['params'] ?? null) ? $request['params'] : array_diff_key($request, ['actor' => 1, 'request_ref' => 1]);
        if (is_array($raw['actor'] ?? null) && is_string($raw['actor']['id'] ?? null)) {
            $raw['actor'] = $raw['actor']['id'];
        }
        $params = self::params($raw, []);
        $result = $params instanceof Result ? $params : (new Data($this->config['data_dir'], $this->store))->run($query, $params);
        return $result->ok
            ? [200, ['ok' => true, 'result' => $result->result]]
            : [200, ['ok' => false, 'error' => ['kind' => $result->errorKind, 'message' => $result->message]]];
    }

    // ------------------------------------------------------------------------------------------ control

    /** @return array{0: int, 1: array<string, mixed>} */
    private function control(string $method, string $route, string $body): array
    {
        if ($route === 'status' || $route === 'info') {
            if ($method !== 'GET') {
                return self::methodNotAllowed();
            }
            return [200, $route === 'status' ? $this->status() : $this->info()];
        }
        if ($route === 'baseline/reset') {
            if ($method !== 'POST') {
                return self::methodNotAllowed();
            }
            $this->store->clearJournal();
            return [200, ['ok' => true]];
        }
        if (preg_match('#^labs/([a-z0-9-]{1,64})/(reset|mode)$#', $route, $match) !== 1) {
            return self::failure(404, 'not_found', 'Not found.');
        }
        [, $lab, $action] = $match;
        if (!isset(self::LABS[$lab])) {
            return self::failure(404, 'not_found', 'Unknown lab.');
        }
        if ($method !== 'POST') {
            return self::methodNotAllowed();
        }
        $request = self::decode($body);
        if ($request === null) {
            return self::failure(400, 'bad_request', 'The request body must be a JSON object.');
        }
        if ($action === 'mode') {
            $mode = $request['mode'] ?? null;
            if (!in_array($mode, Store::MODES, true)) {
                return self::failure(400, 'bad_request', 'Mode must be vulnerable or secure.');
            }
            $this->store->setMode($lab, $mode);
            return [200, ['ok' => true, 'mode' => $mode]];
        }
        $given = $request['seed'] ?? [];
        if (!is_array($given)) {
            return self::failure(400, 'bad_request', 'The seed must be an object.');
        }
        $seed = [];
        foreach (self::LABS[$lab]::SEED as $name) {
            $value = $given[$name] ?? null;
            if (!is_string($value) || $value === '' || strlen($value) > 128 || preg_match('/[\x00-\x1F\x7F]/', $value) === 1) {
                return self::failure(400, 'bad_request', 'Missing or invalid seed value: ' . $name);
            }
            $seed[$name] = $value;
        }
        // The pristine dataset is re-read from the image on every request; the records a lab keeps (GQL-06's
        // saved watches) are dropped.
        $this->store->reset($lab, $seed);
        $this->limiter->clear($lab);
        $this->store->clearLabRecords($lab);
        return [200, ['ok' => true]];
    }

    /** @return array<string, mixed> */
    private function status(): array
    {
        $labs = [];
        foreach (self::LABS as $lab => $class) {
            $state = $this->store->labState($lab);
            $document = Parser::parseFile($this->config['labs_dir'] . '/' . $lab . '/data/' . $class::DATASET);
            $labs[$lab] = [
                'mode' => $state['mode'],
                'seeded' => $state['seeded'],
                'last_reset_at' => $state['last_reset_at'],
                'nodes' => (int) (new \DOMXPath($document))->evaluate('count(//node())'),
            ];
        }
        return ['service' => self::SERVICE, 'labs' => $labs];
    }

    /** @return array<string, mixed> */
    private function info(): array
    {
        return ['service' => self::SERVICE] + self::engine() + [
            'parser' => Parser::settings(),
            'process' => [
                'uid' => function_exists('posix_geteuid') ? posix_geteuid() : null,
                'read_only_root' => self::readOnlyRoot(),
                'egress' => self::egress(),
            ],
        ];
    }

    /** @return array<string, mixed> */
    private static function engine(): array
    {
        return [
            'service' => self::SERVICE,
            'engine' => 'libxml2',
            'engine_version' => LIBXML_DOTTED_VERSION,
            'binding' => 'PHP DOMXPath',
            'binding_version' => PHP_VERSION,
            'xpath_version' => '1.0',
            'variable_binding' => false,
            'quote_available' => XPathQuote::available(),
        ];
    }

    private static function readOnlyRoot(): bool
    {
        $readOnly = false;
        foreach (@file('/proc/mounts', FILE_IGNORE_NEW_LINES) ?: [] as $line) {
            $fields = explode(' ', $line);
            if (($fields[1] ?? '') === '/') {
                $readOnly = in_array('ro', explode(',', $fields[3] ?? ''), true); // the last mount on / wins
            }
        }
        return $readOnly;
    }

    /** True only if a 1-second TCP connection to 1.1.1.1:443 succeeds. */
    private static function egress(): bool
    {
        $socket = @fsockopen('1.1.1.1', 443, $errno, $errstr, 1.0);
        if ($socket === false) {
            return false;
        }
        fclose($socket);
        return true;
    }

    // ------------------------------------------------------------------------------------------ helpers

    /** @param array<string, string> $headers */
    private function authorised(array $headers, string $header, string $key): bool
    {
        $given = $headers[$header] ?? '';
        return $key !== '' && is_string($given) && hash_equals($key, $given);
    }

    /** @return array<string, mixed>|null a decoded JSON object (an empty body counts as {}) */
    private static function decode(string $body): ?array
    {
        if (trim($body) === '') {
            return [];
        }
        try {
            $value = json_decode($body, true, 16, JSON_THROW_ON_ERROR);
        } catch (JsonException) {
            return null;
        }
        return is_array($value) && ($value === [] || !array_is_list($value)) ? $value : null;
    }

    /**
     * Scalars become strings; lists, objects and over-long values are refused (512 characters, both modes).
     *
     * @param list<string> $long names allowed past 512 characters
     * @return array<string, string>|Result
     */
    private static function params(mixed $raw, array $long): array|Result
    {
        if (!is_array($raw) || ($raw !== [] && array_is_list($raw))) {
            return Result::error('validation', "That request isn't valid.");
        }
        $params = [];
        foreach ($raw as $name => $value) {
            if ($value === null) {
                continue;
            }
            if (!is_scalar($value)) {
                return Result::error('validation', "That value isn't valid.");
            }
            $value = is_bool($value) ? ($value ? 'true' : 'false') : (string) $value;
            if (!in_array($name, $long, true) && mb_strlen($value) > self::MAX_PARAM_CHARS) {
                return Result::error('validation', 'That value is too long.');
            }
            $params[(string) $name] = $value;
        }
        return $params;
    }

    /** @return array{0: int, 1: array<string, mixed>} */
    private static function failure(int $status, string $kind, ?string $message = null): array
    {
        $error = ['kind' => $kind];
        if ($message !== null) {
            $error['message'] = $message;
        }
        return [$status, ['ok' => false, 'error' => $error]];
    }

    /** @return array{0: int, 1: array<string, mixed>} */
    private static function methodNotAllowed(): array
    {
        return self::failure(405, 'bad_request', 'Method not allowed.');
    }
}
