"""GraphQL for the Workplace web client (``/graphql``) and for partners' clients (``/partners/graphql``).

The schemas are SDL files in ``nexacorp/graphql``: an endpoint's schema is its base file plus every fragment named
``<endpoint>.<service>.graphql``. Next to each fragment, ``<endpoint>.<service>.json`` maps fields to the data-service
operations that resolve them, with the authentication each field needs. A mapped field calls its operation with the
field's arguments and its parent object; the operation's ``data`` is the field's value and an operation error becomes
a GraphQL error on that field. The portal itself resolves only the viewer and token management, and issues partner
tokens after a partner signs in.

``/graphql`` answers introspection queries; ``/partners/graphql`` does not (partners get the schema with their
onboarding pack).
"""
from __future__ import annotations

import datetime as dt
import hmac
import json
import time
from collections import defaultdict
from functools import lru_cache
from pathlib import Path

from flask import Blueprint, Response, g, request
from graphql import GraphQLError, GraphQLSchema, OperationType, build_schema, execute, parse, specified_rules, validate
from graphql.language import OperationDefinitionNode, StringValueNode
from graphql.utilities import value_from_ast_untyped
from graphql.validation import NoSchemaIntrospectionCustomRule

from .. import auth, db, services
from ..config import API_TOKEN_LIFETIME

bp = Blueprint("graphql", __name__)

SCHEMA_DIR = Path(__file__).resolve().parent.parent / "graphql"
JSON_TYPE = "application/json"
MAX_QUERY = 64 * 1024
MAX_BATCH = 10
MAX_CRITERIA = 16 * 1024
AUTH_KINDS = {"employee": "employee", "partner": "customer"}


# ------------------------------------------------------------------------------------------ errors
def gql_error(message: str, code: str) -> GraphQLError:
    return GraphQLError(message, extensions={"code": code})


def error_response(status: int, message: str) -> Response:
    return Response(json.dumps({"errors": [{"message": message}]}), status=status, content_type=JSON_TYPE)


# ------------------------------------------------------------------------------------------ callers and limits
def _request_actor() -> dict | None:
    """The caller of this HTTP request: an API token, or a signed-in session (POST needs the CSRF header)."""
    if "gql_actor" in g:
        return g.gql_actor
    header = request.headers.get("Authorization", "")
    token = header[7:].strip() if header[:7].lower() == "bearer " else request.headers.get("X-NexaCorp-Token", "")
    actor = None
    if token:
        actor = auth.actor_for_token(token)
    elif auth.current_actor():
        sess, sent = g.get("sess"), request.headers.get("X-CSRF-Token", "")
        if request.method == "GET" or (sess is not None and sent and hmac.compare_digest(sent, sess["csrf"])):
            actor = auth.current_actor()
    g.gql_actor = actor
    return actor


def _authorize(kind: str) -> dict | None:
    if kind == "public":
        return None
    actor = _request_actor()
    if actor is None:
        raise gql_error("Authentication required.", "UNAUTHENTICATED")
    if actor.get("kind") != AUTH_KINDS.get(kind, kind):
        raise gql_error("Your account can't use this field.", "FORBIDDEN")
    return actor


def _allow(key: str, per_minute: int) -> bool:
    """One more request for ``key`` in the last minute, if that stays within ``per_minute``. The counts live in the
    portal database, so the limit holds across the portal's worker processes."""
    now = time.time()
    conn = db.get()
    conn.execute("BEGIN IMMEDIATE")
    try:
        conn.execute("DELETE FROM request_counts WHERE at <= ?", (now - 60,))
        used = conn.execute("SELECT COUNT(*) FROM request_counts WHERE key = ?", (key,)).fetchone()[0]
        allowed = used < per_minute
        if allowed:
            conn.execute("INSERT INTO request_counts (key, at) VALUES (?, ?)", (key, now))
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise
    return allowed


def _limit(field: str, limit: dict, actor: dict | None) -> None:
    """``requests_per_minute`` counts HTTP requests (a batch is one), ``per_request`` the field's uses in the whole
    HTTP request and ``per_operation`` its uses in one operation of a batch."""
    uses = g.setdefault("gql_uses", defaultdict(int))
    uses[field] += 1
    in_operation = g.setdefault("gql_operation_uses", defaultdict(int))
    in_operation[field] += 1
    if uses[field] == 1:
        caller = (actor or {}).get("id") or request.remote_addr or "?"
        if not _allow(f"graphql:{field}:{caller}", int(limit.get("requests_per_minute", 60))):
            g.gql_limited = getattr(g, "gql_limited", set()) | {field}
    if field in getattr(g, "gql_limited", set()):
        raise gql_error("Too many requests. Try again in a minute.", "RATE_LIMITED")
    if uses[field] > int(limit.get("per_request", 1000)):
        raise gql_error(f"A request can use {field.split('.')[1]} at most {limit.get('per_request')} times.",
                        "TOO_MANY_ALIASES")
    if "per_operation" in limit and in_operation[field] > int(limit["per_operation"]):
        raise gql_error(f"An operation can use {field.split('.')[1]} at most {limit['per_operation']} times.",
                        "TOO_MANY_ALIASES")


def _screen(rules: list[str]) -> None:
    """The gateway's content rules for a field: refused when the operation's query text contains one of them
    (case-insensitive). Like the gateway, they read the query text only, not the variables."""
    text = g.get("gql_query", "").lower()
    if any(rule.lower() in text for rule in rules):
        raise gql_error("The request was blocked by the API gateway's content rules.", "REQUEST_BLOCKED")


# ------------------------------------------------------------------------------------------ resolvers
def _issue_partner_token(data) -> dict:
    account = (data or {}).get("account") if isinstance(data, dict) else None
    if not isinstance(account, dict) or not account.get("id"):
        raise gql_error("The e-mail address or PIN is incorrect.", "INVALID_CREDENTIALS")
    actor = auth.customer_actor(account)
    raw, expires = auth.create_token(actor, "Partner GraphQL session", "api", API_TOKEN_LIFETIME)
    services.audit("crm", "graphql.partner_login", f"account={actor['number']}", actor["id"])
    stamp = dt.datetime.fromtimestamp(expires, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return {"token": raw, "expires": stamp, "account": {"number": actor["number"], "company": actor["display"]}}


def operation_resolver(field: str, spec: dict):
    def resolve(parent, info, **args):
        actor = _authorize(spec.get("auth", "employee"))
        if spec.get("screen"):
            _screen(spec["screen"])
        if spec.get("limit"):
            _limit(field, spec["limit"], actor)
        parent_value = parent if isinstance(parent, (dict, list)) else None
        res = services.op(spec["service"], spec["op"], {"args": args, "parent": parent_value}, actor=actor,
                          trigger="api")
        if not res.ok:
            extensions = {"code": (res.kind or "internal").upper()}
            if res.detail:
                extensions["detail"] = res.detail
            raise GraphQLError(res.message or "The request could not be completed.", extensions=extensions)
        data = res.result.get("data")
        if spec.get("issue") == "partner_token":
            return _issue_partner_token(data)
        return data
    return resolve


def _viewer(parent, info):
    actor = _authorize("employee")
    return {"id": actor["id"], "username": actor.get("username", ""), "displayName": actor.get("display", ""),
            "employeeId": actor.get("employee") or None}


def _revoke_api_token(parent, info, id):  # noqa: A002 - the argument name is the schema's
    actor = _authorize("employee")
    return auth.revoke_token(str(id), actor["id"])


PORTAL_FIELDS = {"workplace": {"Query.viewer": _viewer, "Mutation.revokeApiToken": _revoke_api_token}}


# ------------------------------------------------------------------------------------------ scalars
def _json_value(value):
    return value


def _criteria_value(value):
    if not isinstance(value, str):
        raise TypeError("XMLCriteria is a string holding a <criteria> document.")
    if len(value) > MAX_CRITERIA:
        raise TypeError("XMLCriteria is limited to 16 KB.")
    return value


def _criteria_literal(node, variables=None):
    if not isinstance(node, StringValueNode):
        raise TypeError("XMLCriteria is a string holding a <criteria> document.")
    return _criteria_value(node.value)


def _configure_scalars(schema: GraphQLSchema) -> None:
    scalar = schema.type_map.get("JSON")
    if scalar is not None:
        scalar.serialize = _json_value
        scalar.parse_value = _json_value
        scalar.parse_literal = lambda node, variables=None: value_from_ast_untyped(node, variables)
    scalar = schema.type_map.get("XMLCriteria")
    if scalar is not None:
        scalar.serialize = _criteria_value
        scalar.parse_value = _criteria_value
        scalar.parse_literal = _criteria_literal


# ------------------------------------------------------------------------------------------ endpoints
class Endpoint:
    def __init__(self, name: str, introspection: bool):
        self.name = name
        files = sorted(p for p in SCHEMA_DIR.glob(f"{name}*.graphql")
                       if p.stem == name or p.stem.startswith(name + "."))
        self.schema = build_schema("\n".join(p.read_text(encoding="utf-8") for p in files))
        self.fields: dict[str, dict] = {}
        for path in sorted(SCHEMA_DIR.glob(f"{name}.*.json")):
            mapping = json.loads(path.read_text(encoding="utf-8"))
            for field, spec in mapping["fields"].items():
                if field in self.fields:
                    raise ValueError(f"{field} is mapped twice")
                self.fields[field] = {**spec, "service": spec.get("service", mapping["service"])}
        for field, spec in self.fields.items():
            self._field(field).resolve = operation_resolver(field, spec)
        for field, resolver in PORTAL_FIELDS.get(name, {}).items():
            self._field(field).resolve = resolver
        _configure_scalars(self.schema)
        self.rules = (*specified_rules, *(() if introspection else (NoSchemaIntrospectionCustomRule,)))

    def _field(self, field: str):
        type_name, field_name = field.split(".", 1)
        return self.schema.type_map[type_name].fields[field_name]

    def run(self, body, allow_mutations: bool = True) -> dict:
        if not isinstance(body, dict) or not isinstance(body.get("query"), str) or not body["query"].strip():
            return {"errors": [{"message": "Send a GraphQL query in the query field."}]}
        variables = body.get("variables")
        if variables is not None and not isinstance(variables, dict):
            return {"errors": [{"message": "variables must be a JSON object."}]}
        if len(body["query"]) > MAX_QUERY:
            return {"errors": [{"message": "The query is larger than 64 KB."}]}
        try:
            document = parse(body["query"])
        except GraphQLError as exc:
            return {"errors": [exc.formatted]}
        errors = validate(self.schema, document, self.rules)
        if errors:
            return {"errors": [e.formatted for e in errors]}
        operation_name = body.get("operationName") if isinstance(body.get("operationName"), str) else None
        if not allow_mutations:
            for definition in document.definitions:
                if isinstance(definition, OperationDefinitionNode) and definition.operation != OperationType.QUERY \
                        and (operation_name is None or (definition.name and definition.name.value == operation_name)):
                    return {"errors": [{"message": "Send mutations with POST."}]}
        g.gql_query = body["query"]
        g.gql_operation_uses = defaultdict(int)
        result = execute(self.schema, document, variable_values=variables, operation_name=operation_name)
        out = {"data": result.data}
        if result.errors:
            out["errors"] = [e.formatted for e in result.errors]
        return out


@lru_cache(maxsize=2)
def endpoint(name: str) -> Endpoint:
    return Endpoint(name, introspection=(name == "workplace"))


def _serve(name: str) -> Response:
    api = endpoint(name)
    if request.method == "GET":
        if "query" not in request.args:
            return error_response(400, "Send a GraphQL query: POST application/json, or GET ?query=.")
        try:
            variables = json.loads(request.args["variables"]) if request.args.get("variables") else None
        except ValueError:
            return error_response(400, "variables must be JSON.")
        body = {"query": request.args["query"], "variables": variables,
                "operationName": request.args.get("operationName")}
        return Response(json.dumps(api.run(body, allow_mutations=False)), content_type=JSON_TYPE)
    if request.mimetype != JSON_TYPE:
        return error_response(415, "Send the request as application/json.")
    raw = request.get_data(cache=True)
    if len(raw) > MAX_QUERY:
        return error_response(413, "The request is larger than 64 KB.")
    try:
        body = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        return error_response(400, "The request body is not valid JSON.")
    if isinstance(body, list):
        if not body or len(body) > MAX_BATCH:
            return error_response(400, f"A batch holds 1 to {MAX_BATCH} operations.")
        return Response(json.dumps([api.run(item) for item in body]), content_type=JSON_TYPE)
    result = api.run(body)
    status = 400 if "data" not in result else 200
    return Response(json.dumps(result), status=status, content_type=JSON_TYPE)


@bp.route("/graphql", methods=["GET", "POST"])
def workplace():
    return _serve("workplace")


@bp.route("/partners/graphql", methods=["GET", "POST"])
def partners():
    return _serve("partners")
