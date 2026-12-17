import secrets
import time

import pytest
from fastapi.testclient import TestClient
from main import app
from models.contracts import Principal
from routes import chat, documents, search, session, status
from services.accounts import AccountStore
from services.bm25_index import BM25IndexService
from services.dense_index import DenseIndexService
from services.ingestion import DocumentIngestionService
from services.quality_retriever import QualityRetriever
from tests.test_dense_index import KeywordEmbedder, add_document

client = TestClient(app)


@pytest.fixture()
def store(tmp_path, monkeypatch):
    accounts = AccountStore(tmp_path / "accounts.sqlite")
    monkeypatch.setattr(session, "accounts", accounts)
    service = DocumentIngestionService(tmp_path / "catalog")
    monkeypatch.setattr(search, "ingestion_service", service)
    monkeypatch.setattr(documents, "ingestion_service", service)
    monkeypatch.setattr(documents, "dense_index", None)
    monkeypatch.setattr(status, "metadata_store", service.metadata_store)
    return service


def login(name, *categories, admin=False):
    password = secrets.token_urlsafe()
    session.accounts.save(Principal(username=name, admin=admin, categories=categories), password)
    response = client.post("/api/session", json={"username": name, "password": password})
    assert response.status_code == 200
    return {"Authorization": "Bearer " + response.json()["access_token"]}


def test_authentication_and_revocation(store, monkeypatch):
    assert client.get("/health").is_success
    invalid = "sensitive" * 40
    result = client.post("/api/session", json={"username": "demo", "password": invalid})
    assert result.status_code == 422
    assert invalid not in result.text
    assert (
        client.post("/api/session", json={"username": "demo", "password": "guess"}).status_code
        == 401
    )
    assert client.get("/api/docs", headers={"Authorization": "Bearer invalid"}).status_code == 401
    assert client.get("/api/runtime/status").status_code == 401
    assert client.post("/api/ask", json={"question": "x"}).status_code == 401
    assert client.post("/api/upload", content=b"bad").status_code == 401
    assert (
        "access-control-allow-origin"
        not in client.get("/health", headers={"Origin": "https://other.invalid"}).headers
    )
    auth = login("owner", admin=True)
    assert client.get("/api/session", headers=auth).json()["admin"]
    assert client.delete("/api/session", headers=auth).status_code == 204
    assert client.get("/api/session", headers=auth).status_code == 401
    auth = login("owner", admin=True)
    session.accounts.remove("owner")
    assert client.get("/api/session", headers=auth).status_code == 401
    auth = login("owner", admin=True)
    future = time.time() + 36000
    monkeypatch.setattr(time, "time", lambda: future)
    assert client.get("/api/session", headers=auth).status_code == 401


def test_reader_scope_before_ranking_and_generation(store, monkeypatch, tmp_path):
    catalog = store.metadata_store
    add_document(catalog, "a", "cats.md", "HR", "Cats are quiet.")
    add_document(catalog, "b", "private.md", "Finance", "Cats private payroll.")
    dense = DenseIndexService(tmp_path / "dense", KeywordEmbedder(), catalog)
    lexical = BM25IndexService(tmp_path / "bm", catalog)
    dense.rebuild_from_store()
    lexical.rebuild_from_store()
    monkeypatch.setattr(chat, "dense_index", dense)
    monkeypatch.setattr(chat, "quality_retriever", QualityRetriever(dense, lexical))

    def generate(*, sources, **kwargs):
        assert [s["filename"] for s in sources] == ["cats.md"]
        return "Cats are quiet. [S1]", 0.9, "High"

    monkeypatch.setattr(chat.llm_service, "generate_answer", generate)
    hr = login("reader", "HR")
    finance = login("finance", "Finance")
    for headers, name in [(hr, "cats.md"), (finance, "private.md")]:
        assert [d["filename"] for d in client.get("/api/docs", headers=headers).json()] == [name]
        assert client.get("/api/runtime/status", headers=headers).json()["document_count"] == 1
    assert client.get("/api/config/", headers=hr).json()["categories"] == ["HR"]
    for profile in ["fast", "quality"]:
        body = {"question": "cats", "retrieval_profile": profile}
        answer = client.post("/api/ask", json=body, headers=hr)
        assert answer.status_code == 200 and "private" not in answer.text
        assert answer.json()["citations"][0]["doc_id"] == "a"
        assert (
            client.post("/api/ask", json={**body, "category": "Finance"}, headers=hr).status_code
            == 403
        )
    for method, path in [
        ("POST", "upload"),
        ("DELETE", "doc/b"),
        ("POST", "doc/b/reindex"),
        ("POST", "sources/sync"),
        ("GET", "sources/status"),
        ("GET", "models/"),
        ("POST", "models/select"),
        ("POST", "models/download"),
    ]:
        assert client.request(method, "/api/" + path, headers=hr, json={}).status_code == 403


def test_upload_rejects_oversize_bad_and_incomplete_forms(store):
    owner = login("owner", admin=True)
    store.max_file_size = 64
    batch = [("files", ("a.txt", b"a" * 33)), ("files", ("b.txt", b"b" * 32))]
    assert client.post("/api/upload", headers=owner, files=batch).status_code == 413
    for filename, data, code in [
        ("x.txt", b"x" * 65, 413),
        ("x.pdf", b"broken", 400),
        ("x.pdf", b"%PDF-not-readable", 400),
        ("x.txt", b"", 400),
    ]:
        response = client.post("/api/upload", headers=owner, files={"files": (filename, data)})
        assert response.status_code == code
    headers = {**owner, "Content-Type": "multipart/form-data; boundary=demo"}
    part = (
        b'--demo\r\nContent-Disposition: form-data; name="files"; filename="incomplete.txt"\r\n\r\n'
    )
    assert client.post("/api/upload", headers=headers, content=part + b"partial").status_code == 400
    assert (
        client.post("/api/upload", headers=headers, content=iter([part, b"a" * 100])).status_code
        == 413
    )
    assert not list(store.documents_root.rglob("*.*"))
    assert all(d.status.value == "failed" for d in store.metadata_store.list_documents())


def test_interrupted_write_cleans_temp_file(store, monkeypatch):
    def interrupt(stream, target, **kwargs):
        target.write(b"partial")
        raise OSError("write interrupted")

    monkeypatch.setattr("services.ingestion.shutil.copyfileobj", interrupt)
    response = client.post(
        "/api/upload",
        headers=login("owner", admin=True),
        files={"files": ("upload.txt", b"an example")},
    )
    assert response.status_code == 400
    assert not list(store.documents_root.rglob("*.*"))


def test_search_and_preview_without_models(store, monkeypatch):
    reader = login("staff", "HR")
    other = login("other", "Finance")
    data = "Référence AX-72. Révision trimestrielle.".encode()
    doc = store.ingest("entretien.md", data, category="HR").document
    store.ingest("finance.txt", b"AX-72 secret", category="Finance")
    monkeypatch.setattr(search, "dense_index", None)
    monkeypatch.setattr(search, "quality_retriever", None)
    monkeypatch.setattr(
        chat.llm_service, "generate_answer", lambda **kw: pytest.fail("Unexpected LLM")
    )
    assert client.post("/api/search", json={"query": "AX-72"}).status_code == 401
    for query in ("AX-72", "référence", "entretien.md", "trimestrielle révision"):
        result = client.post("/api/search", headers=reader, json={"query": query}).json()
        assert result["elapsed_ms"] >= 0
        (hit,) = result["results"]
        assert hit["document_id"] == doc.id and hit["excerpt"] == data.decode()
    for mode in ("semantic", "hybrid"):
        assert (
            client.post(
                "/api/search", headers=reader, json={"query": "AX", "mode": mode}
            ).status_code
            == 503
        )
    assert (
        client.post("/api/search", headers=reader, json={"query": "AX-99"}).json()["results"] == []
    )
    assert (
        client.post(
            "/api/search", headers=reader, json={"query": "AX", "category": "Finance"}
        ).status_code
        == 403
    )
    assert client.post("/api/search", headers=reader, json={"query": " "}).status_code == 400
    path = f"/api/doc/{doc.id}/"
    for action in ("preview", "download"):
        assert client.get(path + action).status_code == 401
        assert client.get(path + action, headers=other).status_code == 404
    assert client.get(path + "preview?page=1", headers=reader).json() == hit
    assert client.get(path + "preview?index=9", headers=reader).status_code == 404
    download = client.get(path + "download", headers=reader)
    assert download.content == data and "attachment" in download.headers["content-disposition"]
    doc.original_path = str(store.metadata_store.database_path)
    store.metadata_store.save_document(doc)
    assert client.get(path + "download", headers=reader).status_code == 404


def test_semantic_hybrid_and_pinned_evidence(store, monkeypatch, tmp_path):
    reader = login("staff", "HR")
    catalog = store.metadata_store
    add_document(catalog, "a", "cats.md", "HR", "Cats are quiet.")
    add_document(catalog, "b", "private.md", "Finance", "Cats private payroll.")
    dense = DenseIndexService(tmp_path / "dense", KeywordEmbedder(), catalog)
    lexical = BM25IndexService(tmp_path / "bm", catalog)
    dense.rebuild_from_store()
    lexical.rebuild_from_store()
    monkeypatch.setattr(search, "dense_index", dense)
    monkeypatch.setattr(search, "quality_retriever", QualityRetriever(dense, lexical))
    monkeypatch.setattr(chat.llm_service, "model_ready", False)
    for mode in ("semantic", "hybrid"):
        response = client.post("/api/search", headers=reader, json={"query": "cats", "mode": mode})
        (hit,) = response.json()["results"]
        assert hit["document_id"] == "a"
    body = {"question": "Which animal?", "evidence_chunk_id": hit["chunk_id"]}
    assert client.post("/api/ask", headers=reader, json=body).status_code == 503
    monkeypatch.setattr(chat.llm_service, "model_ready", True)

    def generate(**kw):
        assert kw["retrieval_profile"] == "selected"
        assert [s["excerpt"] for s in kw["sources"]] == ["Cats are quiet."]
        return "Cats [S1]", 0.0, "Unscored"

    monkeypatch.setattr(chat.llm_service, "generate_answer", generate)
    answer = client.post("/api/ask", headers=reader, json=body)
    assert answer.json()["citations"][0]["chunk_id"] == hit["chunk_id"]
    body["evidence_chunk_id"] = catalog.get_chunks("b")[0].id
    assert client.post("/api/ask", headers=reader, json=body).status_code == 404


def test_generation_toggle(monkeypatch):
    from services.settings import RuntimeSettings

    monkeypatch.setenv("DOCMIND_GENERATION_ENABLED", "false")
    assert not RuntimeSettings.from_environment().generation_enabled


def test_office_and_pdf_locations(store):
    from io import BytesIO
    from pathlib import Path

    from docx import Document
    from openpyxl import Workbook
    from pptx import Presentation

    reader = login("reader", "HR")
    word = Document()
    word.add_paragraph("Reference A-204")
    slides = Presentation()
    for title in ["Introduction", "Inventory A-204"]:
        slide = slides.slides.add_slide(slides.slide_layouts[0])
        slide.shapes.title.text = title
    book = Workbook()
    book.active.append(["Header"])
    book.create_sheet("Warehouse").append(["Item A-204"])
    for filename, office, kind, page in [
        ("note.docx", word, "page", 1),
        ("brief.pptx", slides, "slide", 2),
        ("parts.xlsx", book, "sheet", 2),
    ]:
        stream = BytesIO()
        office.save(stream)
        doc = store.ingest(filename, stream.getvalue(), category="HR").document
        result = client.get(f"/api/doc/{doc.id}/preview?page={page}", headers=reader).json()
        assert result["location_type"] == kind
        assert result["location_value"] == str(page)
        assert "A-204" in result["excerpt"]

    demo = Path(__file__).resolve().parents[2] / "demo"
    pdf = demo / "Staff-Handbook.pdf"
    doc = store.ingest(pdf.name, pdf.read_bytes(), category="HR").document
    result = client.get(f"/api/doc/{doc.id}/preview?page=2", headers=reader).json()
    assert "24" in result["excerpt"] and result["location_value"] == "2"
    for file in (demo / "search").glob("*.txt"):
        store.ingest(file.name, file.read_bytes(), category="HR")
    for code, expected in [("MN-047", "12 juin 2026"), ("MN-074", "18 June 2026")]:
        (hit,) = client.post("/api/search", headers=reader, json={"query": code}).json()["results"]
        assert expected in hit["excerpt"]
