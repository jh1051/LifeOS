#!/usr/bin/env python3
"""Lightweight backend for LifeOS tasks. Stores in a JSON file."""

import json
import os
import uuid
import datetime
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse

DATA_FILE = os.path.join(os.path.dirname(__file__), "tasks.json")


def load_tasks():
    if os.path.exists(DATA_FILE):
        with open(DATA_FILE) as f:
            return json.load(f)
    return []


def save_tasks(tasks):
    with open(DATA_FILE, "w") as f:
        json.dump(tasks, f, indent=2)


def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def parse_path(path):
    """Parse /api/tasks or /api/tasks/<id> or /api/tasks/<id>/complete."""
    parts = path.strip("/").split("/")
    if len(parts) == 2 and parts[0] == "api" and parts[1] == "tasks":
        return {"resource": "tasks", "id": None, "action": None}
    if len(parts) == 3 and parts[0] == "api" and parts[1] == "tasks":
        return {"resource": "tasks", "id": parts[2], "action": None}
    if len(parts) == 4 and parts[0] == "api" and parts[1] == "tasks" and parts[3] == "complete":
        return {"resource": "tasks", "id": parts[2], "action": "complete"}
    if len(parts) == 4 and parts[0] == "api" and parts[1] == "tasks" and parts[3] == "move":
        return {"resource": "tasks", "id": parts[2], "action": "move"}
    return None


def read_body(self):
    content_length = int(self.headers.get("Content-Length", 0))
    body = self.rfile.read(content_length)
    return json.loads(body) if body else {}


def json_response(self, data, status=200):
    self.send_response(status)
    self.send_header("Content-Type", "application/json")
    self.send_header("Access-Control-Allow-Origin", "*")
    self.end_headers()
    self.wfile.write(json.dumps(data).encode())


class LifeOSHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        parsed = urlparse(self.path)
        info = parse_path(parsed.path)

        if info and info["resource"] == "tasks" and info["id"] is None:
            json_response(self, load_tasks())
            return

        # Serve static files
        path = parsed.path
        if path == "/" or path == "":
            path = "/index.html"
        filepath = os.path.join(os.path.dirname(__file__), path.lstrip("/"))
        if os.path.isfile(filepath):
            self.send_response(200)
            if path.endswith(".html"):
                self.send_header("Content-Type", "text/html")
            elif path.endswith(".css"):
                self.send_header("Content-Type", "text/css")
            elif path.endswith(".js"):
                self.send_header("Content-Type", "application/javascript")
            else:
                self.send_header("Content-Type", "application/octet-stream")
            self.end_headers()
            with open(filepath, "rb") as f:
                self.wfile.write(f.read())
        else:
            self.send_response(404)
            self.end_headers()

    def do_POST(self):
        parsed = urlparse(self.path)
        info = parse_path(parsed.path)

        if info and info["resource"] == "tasks" and info["id"] is None:
            data = read_body(self)
            if "title" not in data or not data["title"].strip():
                json_response(self, {"error": "title is required"}, 400)
                return

            ts = now()
            task = {
                "id": str(uuid.uuid4()),
                "title": data["title"].strip(),
                "description": data.get("description", ""),
                "category": data.get("category", ""),
                "priority": data.get("priority", "none"),
                "due_date": data.get("due_date", ""),
                "completed": False,
                "status": data.get("status", "inbox"),
                "created_at": ts,
                "updated_at": ts,
            }
            tasks = load_tasks()
            tasks.append(task)
            save_tasks(tasks)
            json_response(self, task, 201)
            return

        if info and info["resource"] == "tasks" and info["action"] == "complete":
            tasks = load_tasks()
            for t in tasks:
                if t["id"] == info["id"]:
                    t["completed"] = True
                    t["status"] = "done"
                    t["updated_at"] = now()
                    save_tasks(tasks)
                    json_response(self, t)
                    return
            json_response(self, {"error": "task not found"}, 404)
            return

        if info and info["resource"] == "tasks" and info["action"] == "move":
            data = read_body(self)
            tasks = load_tasks()
            for t in tasks:
                if t["id"] == info["id"]:
                    new_status = data.get("status", t.get("status", "inbox"))
                    if new_status not in ("inbox", "active", "done"):
                        json_response(self, {"error": "invalid status"}, 400)
                        return
                    t["status"] = new_status
                    if new_status == "done":
                        t["completed"] = True
                    else:
                        t["completed"] = False
                    t["updated_at"] = now()
                    save_tasks(tasks)
                    json_response(self, t)
                    return
            json_response(self, {"error": "task not found"}, 404)
            return

        self.send_response(404)
        self.end_headers()

    def do_PATCH(self):
        parsed = urlparse(self.path)
        info = parse_path(parsed.path)

        if info and info["resource"] == "tasks" and info["id"] is not None and info["action"] is None:
            data = read_body(self)
            tasks = load_tasks()
            for t in tasks:
                if t["id"] == info["id"]:
                    if "title" in data:
                        t["title"] = data["title"].strip()
                    if "description" in data:
                        t["description"] = data["description"]
                    if "category" in data:
                        t["category"] = data["category"]
                    if "priority" in data:
                        t["priority"] = data["priority"]
                    if "due_date" in data:
                        t["due_date"] = data["due_date"]
                    if "completed" in data:
                        t["completed"] = bool(data["completed"])
                    t["updated_at"] = now()
                    save_tasks(tasks)
                    json_response(self, t)
                    return
            json_response(self, {"error": "task not found"}, 404)
            return

        self.send_response(404)
        self.end_headers()

    def do_DELETE(self):
        parsed = urlparse(self.path)
        info = parse_path(parsed.path)

        if info and info["resource"] == "tasks" and info["id"] is not None and info["action"] is None:
            tasks = load_tasks()
            before = len(tasks)
            tasks = [t for t in tasks if t["id"] != info["id"]]
            if len(tasks) == before:
                json_response(self, {"error": "task not found"}, 404)
                return
            save_tasks(tasks)
            json_response(self, {"deleted": info["id"]})
            return

        self.send_response(404)
        self.end_headers()

    def do_OPTIONS(self):
        self.send_response(200)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, PATCH, DELETE, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()


if __name__ == "__main__":
    port = 9099
    print(f"LifeOS server on http://0.0.0.0:{port}")
    server = HTTPServer(("0.0.0.0", port), LifeOSHandler)
    server.serve_forever()
