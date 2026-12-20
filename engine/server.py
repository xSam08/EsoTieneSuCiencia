"""Internal HTTP health endpoint; job execution will be implemented later."""
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from engine.health import check_environment


def create_server(report, host="0.0.0.0", port=8000):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path == "/health":
                status, payload = 200, report
            else:
                status, payload = 404, {"error": "not_found"}
            body = json.dumps(payload).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    return ThreadingHTTPServer((host, port), Handler)


def main():
    with create_server(check_environment()) as server:
        print("Production health endpoint listening on port 8000", flush=True)
        server.serve_forever()


if __name__ == "__main__":
    main()
