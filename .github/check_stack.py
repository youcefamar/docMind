"""Check a disposable CI stack through the public web port, without weights."""
import http.cookiejar
import json
import os
import secrets
import subprocess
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
payload = (b'--sample\r\nContent-Disposition: form-data; name="files"; filename="demo.txt"\r\n'
           b'Content-Type: text/plain\r\n\r\nSample handbook\r\n--sample--\r\n')
row = request("upload", "POST", payload, content_type="multipart/form-data; boundary=sample")[0]
assert row["status"] == "partially_indexed"
subprocess.run(["docker", "compose", "up", "--force-recreate", "--wait",
                "--wait-timeout", "240"], check=True)
assert request("docs")[0]["id"] == row["doc_id"]
request("session", "DELETE", expected=204)
request("docs", expected=401)
login("reader", "--categories", "HR")
with client.open(origin + "/admin", timeout=30) as page:
    assert page.url == origin + "/chat"
assert request("docs") == []
request("doc/" + row["doc_id"], "DELETE", expected=403)
print("Authentication, upload, persistence, logout and reader isolation passed.")
