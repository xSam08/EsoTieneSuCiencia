"""Internal production HTTP API, available only on the Compose network."""
from datetime import date, datetime
import json
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

from engine.assets import AssetError, AssetManager, invalid
from engine.health import check_environment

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


def create_server(report, host="0.0.0.0", port=8000, manager=None):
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
                return 200, report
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
    with create_server(check_environment(), manager=manager) as server:
        print("Internal production API listening on port 8000", flush=True)
        server.serve_forever()


if __name__ == "__main__":
    main()
