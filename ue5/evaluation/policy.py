"""Example inference endpoint. No GPU, training data or model required."""
import argparse
import base64
from http.server import BaseHTTPRequestHandler, HTTPServer
import json


def predict(step, instruction, pose, png):
    # Replace with a model call. Actions are local forward/right/down m, turns in degrees.
    if step == 0:
        return {"delta": [0.15, 0, 0, 0, 0, 0]}
    if step == 1:
        return {"delta": [0, 0, 0, 0, 0, 15]}
    return {"stop": True}


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        if self.path != "/step":
            return self.send_error(404)
        try:
            length = int(self.headers["Content-Length"])
            if not 0 < length <= 32 * 1024**2:
                return self.send_error(413)
            msg = json.loads(self.rfile.read(length))
            png = base64.b64decode(msg["png"], validate=True)
            if not png.startswith(b"\x89PNG\r\n\x1a\n"):
                raise ValueError
            result = predict(msg["step"], msg["instruction"], msg["pose"], png)
        except (KeyError, TypeError, ValueError):
            return self.send_error(400)
        payload = json.dumps(result, allow_nan=False).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8080)
    with HTTPServer(("127.0.0.1", parser.parse_args().port), Handler) as server:
        server.serve_forever()
