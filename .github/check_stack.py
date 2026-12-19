"""Check a disposable CI stack through the public web port, without weights."""
import http.cookiejar
import json
import os
import secrets
import subprocess
from pathlib import Path
import urllib.error
import urllib.request

project = os.environ["COMPOSE_PROJECT_NAME"]
if not project.startswith("docmindci"):
    raise SystemExit("Use a dedicated docmindci project. This test recreates containers.")
origin = "http://127.0.0.1:" + os.getenv("DOCMIND_PORT", "3000")
client = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))


def request(path, method="GET", body=None, expected=200, content_type="application/json"):
    req = urllib.request.Request(origin + "/api/backend/" + path, method=method, data=body,
                                 headers={"Origin": origin, "Content-Type": content_type})
    try:
        response = client.open(req, timeout=45)
    except urllib.error.HTTPError as error:
        response = error
    if response.status != expected:
        raise RuntimeError(f"{method} {path}: expected {expected}, got {response.status}")
    return json.loads(response.read() or b"null")


def login(name, *options):
    password = secrets.token_urlsafe()
    subprocess.run(["docker", "compose", "exec", "-T", "backend", "python", "-m",
                    "scripts.account", name, "--password-stdin", *options],
                   input=password + "\n", text=True, check=True)
    body = json.dumps({"username": name, "password": password}).encode()
    request("session", "POST", body)


with client.open(origin + "/admin", timeout=30) as page:
    assert page.url == origin + "/login"
request("docs", expected=401)
login("owner", "--admin")
demo = Path(__file__).resolve().parents[1] / "demo"
cases = [
    (demo / "Staff-Handbook.pdf", "annual leave", "24 days", "2"),
    (demo / "search/Atelier-Nord.txt", "MN-047", "12 juin 2026", "1"),
    (demo / "search/Workshop-East.txt", "MN-074", "18 June 2026", "1"),
]
uploaded = set()
for file, query, evidence, page_number in cases:
    payload = (
        f'--sample\r\nContent-Disposition: form-data; name="files"; filename="{file.name}"\r\n'
        'Content-Type: application/octet-stream\r\n\r\n'
    ).encode() + file.read_bytes() + b"\r\n--sample--\r\n"
    row, = request("upload", "POST", payload, content_type="multipart/form-data; boundary=sample")
    assert row["status"] == "partially_indexed"
    uploaded.add(row["doc_id"])
    search_body = json.dumps({"query": query}).encode()
    hit, = request("search", "POST", search_body)["results"]
    assert hit["document_id"] == row["doc_id"] and hit["location_value"] == page_number
    preview_path = "doc/" + row["doc_id"] + "/preview?page=" + page_number
    assert evidence in request(preview_path)["excerpt"]
assert not request("search", "POST", b'{"query":"MN-099"}')["results"]
subprocess.run(["docker", "compose", "up", "--force-recreate", "--wait",
                "--wait-timeout", "240"], check=True)
assert {doc["id"] for doc in request("docs")} == uploaded
request("session", "DELETE", expected=204)
request("docs", expected=401)
login("reader", "--categories", "HR")
with client.open(origin + "/admin", timeout=30) as page:
    assert page.url == origin + "/chat"
assert request("docs") == []
assert request("search", "POST", search_body)["results"] == []
request(preview_path, expected=404)
request("doc/" + row["doc_id"] + "/download", expected=404)
request("doc/" + row["doc_id"], "DELETE", expected=403)
print("Authentication, upload, persistence, logout and reader isolation passed.")
