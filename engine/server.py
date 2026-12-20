"""Internal production HTTP API, available only on the Compose network."""
from datetime import date, datetime
import json
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

from engine.assets import AssetError, AssetManager, invalid
from engine.health import check_environment
from engine.planning import EpisodeManager

MAX_BODY = 256 * 1024
ASSET_ROUTE = re.compile(r"/assets/([1-9][0-9]{0,18})(?:/(versions|validate|archive)(?:/([1-9][0-9]{0,9})(/validate)?)?)?")


def json_default(value):
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    raise TypeError("Unsupported JSON value")


def reject_constant(value):
    raise ValueError(f"Invalid JSON constant: {value}")


def parse_number(value, label, minimum, maximum):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{1,19}", value):
        raise invalid(f"Invalid {label}")
    number = int(value)
    if not minimum <= number <= maximum:
        raise invalid(f"Invalid {label}")
    return number


def create_server(report, host="0.0.0.0", port=8000, manager=None, planner=None):
    class Handler(BaseHTTPRequestHandler):
        def setup(self):
            super().setup()
            self.connection.settimeout(30)

        def respond(self, status, payload):
            body = json.dumps(payload, default=json_default, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def read_body(self):
            if self.headers.get("Transfer-Encoding"):
                raise invalid("Chunked requests are not supported")
            if self.headers.get_content_type() != "application/json":
                raise AssetError(415, "unsupported_media_type", "Expected application/json")
            size = parse_number(self.headers.get("Content-Length"), "Content-Length", 1, 9223372036854775807)
            if size > MAX_BODY:
                raise AssetError(413, "payload_too_large", "Request exceeds 256 KiB")
            try:
                payload = json.loads(self.rfile.read(size), parse_constant=reject_constant)
            except (ValueError, UnicodeError) as exc:
                raise invalid("Invalid JSON") from exc
            if not isinstance(payload, dict):
                raise invalid("Expected a JSON object")
            return payload

        def dispatch(self, method):
            url = urlsplit(self.path)
            if method == "GET" and url.path == "/health":
                if manager is not None:
                    manager.ready()
                if planner is not None:
                    planner.ready()
                return 200, report
            if planner is not None and (url.path.startswith("/episodes") or url.path == "/pronunciations"):
                return self.dispatch_planning(method, url)
            if manager is None:
                return 404, {"error": "not_found"}
            if url.path == "/assets":
                if method == "POST":
                    created, payload = manager.register(self.read_body())
                    return (201 if created else 200), payload
                try:
                    query = parse_qs(url.query, keep_blank_values=True, max_num_fields=70)
                except ValueError as exc:
                    raise invalid("Too many search filters") from exc
                if set(query) - {"q", "kind", "tag", "limit", "offset"}:
                    raise invalid("Unknown search filter")

                def single(key, default=None):
                    values = query.get(key, [default])
                    if len(values) != 1:
                        raise invalid(f"Repeated {key}")
                    return values[0]

                limit = parse_number(single("limit", "50"), "limit", 1, 100)
                offset = parse_number(single("offset", "0"), "offset", 0, 1000000)
                return 200, {"items": manager.search(single("q", ""), single("kind"), query.get("tag", []), limit, offset),
                             "limit": limit, "offset": offset}
            match = ASSET_ROUTE.fullmatch(url.path)
            if match:
                asset_id = parse_number(match[1], "asset id", 1, 9223372036854775807)
                action, version, validate_suffix = match[2], match[3], match[4]
                if version and action != "versions":
                    return 404, {"error": "not_found"}
                if method == "GET":
                    if not action:
                        return 200, manager.get(asset_id)
                    if action == "versions" and not version:
                        return 200, {"items": manager.versions(asset_id)}
                    if action == "validate" or validate_suffix:
                        number = parse_number(version, "version", 1, 2147483647) if version else None
                        return 200, manager.validate(asset_id, number)
                    if version:
                        number = parse_number(version, "version", 1, 2147483647)
                        for item in manager.versions(asset_id):
                            if item["version"] == number:
                                return 200, item
                        return 404, {"error": "not_found"}
                if method == "POST":
                    if action == "versions" and not version:
                        created, payload = manager.add_version(asset_id, self.read_body())
                        return (201 if created else 200), payload
                    if action == "archive" and not version:
                        if self.read_body() != {}:
                            raise invalid("Archive expects an empty JSON object")
                        return 200, manager.archive(asset_id)
                return 405, {"error": "method_not_allowed"}
            return 404, {"error": "not_found"}

        def dispatch_planning(self, method, url):
            def result(pair):
                created, data = pair
                return (201 if created else 200), data

            def identifier(value):
                return parse_number(value, "id", 1, 9223372036854775807)

            def filters(allowed):
                try:
                    query = parse_qs(url.query, keep_blank_values=True, max_num_fields=3)
                except ValueError as exc:
                    raise invalid("Too many query filters") from exc
                if set(query) - allowed or any(len(v) != 1 for v in query.values()):
                    raise invalid("Invalid query filters")
                return {k: v[0] for k, v in query.items()}

            if url.path == "/episodes":
                if method == "POST":
                    filters(set())
                    return result(planner.create_episode(self.read_body()))
                q = filters({"limit", "offset"})
                limit = parse_number(q.get("limit", "50"), "limit", 1, 100)
                offset = parse_number(q.get("offset", "0"), "offset", 0, 1000000)
                return 200, {"items": planner.list_episodes(limit, offset), "limit": limit, "offset": offset}
            if url.path == "/pronunciations":
                if method == "POST":
                    filters(set())
                    return result(planner.add_pronunciation(self.read_body()))
                q = filters({"language"})
                return 200, {"items": planner.pronunciations(q.get("language", "es-CO"))}
            filters(set())
            episode_match = re.fullmatch(r"/episodes/([1-9][0-9]{0,18})(?:/(sources|scripts|history))?", url.path)
            if episode_match:
                episode = identifier(episode_match[1])
                action = episode_match[2]
                if method == "GET":
                    if action is None:
                        return 200, planner.get_episode(episode)
                    if action == "history":
                        return 200, {"items": planner.history(episode)}
                    if action == "sources":
                        return 200, {"items": planner.sources(episode)}
                    if action == "scripts":
                        return 200, {"items": planner.scripts(episode)}
                if method == "POST":
                    if action == "sources":
                        return result(planner.add_source(episode, self.read_body()))
                    if action == "scripts":
                        return result(planner.add_script(episode, self.read_body()))
                return 405, {"error": "method_not_allowed"}
            source_match = re.fullmatch(r"/episodes/([1-9][0-9]{0,18})/sources/([1-9][0-9]{0,18})/review", url.path)
            if source_match:
                if method == "POST":
                    return 200, planner.review_source(identifier(source_match[1]), identifier(source_match[2]), self.read_body())
                return 405, {"error": "method_not_allowed"}
            script_match = re.fullmatch(r"/episodes/([1-9][0-9]{0,18})/scripts/([1-9][0-9]{0,18})(?:/(scenes|review))?", url.path)
            if script_match:
                episode, script = identifier(script_match[1]), identifier(script_match[2])
                action = script_match[3]
                if method == "GET":
                    if action is None:
                        return 200, planner.get_script(episode, script)
                    if action == "scenes":
                        return 200, {"items": planner.scenes(episode, script)}
                if method == "POST":
                    if action == "scenes":
                        created, data = planner.plan(episode, script, self.read_body())
                        return (201 if created else 200), {"items": data}
                    if action == "review":
                        return result(planner.review(episode, script, self.read_body()))
                return 405, {"error": "method_not_allowed"}
            return 404, {"error": "not_found"}

        def handle_request(self, method):
            try:
                status, payload = self.dispatch(method)
            except AssetError as exc:
                status, payload = exc.status, {"error": exc.code, "message": str(exc)}
            except Exception as exc:
                # Never expose connection strings, file contents or database diagnostics.
                self.log_error("Request failed: %s", type(exc).__name__)
                status, payload = 503, {"error": "service_unavailable"}
            self.respond(status, payload)

        def do_GET(self):
            self.handle_request("GET")

        def do_POST(self):
            self.handle_request("POST")

    return ThreadingHTTPServer((host, port), Handler)


def main():
    manager = AssetManager.from_environment()
    with create_server(check_environment(), manager=manager, planner=EpisodeManager(manager.connect)) as server:
        print("Internal production API listening on port 8000", flush=True)
        server.serve_forever()


if __name__ == "__main__":
    main()
