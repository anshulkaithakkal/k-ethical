import pytest
from fastapi.testclient import TestClient

from k_ethical import citations, settings
from k_ethical.app import create_app
from k_ethical.cases import Cases
from k_ethical.citations import Result
from k_ethical.store import Store

OURS = {"X-K-Ethical": "1"}


@pytest.fixture
def client(firm):
    with TestClient(create_app(), base_url="http://127.0.0.1:8765", headers=OURS) as client:
        assert client.post("/api/index", json={"folder": str(firm)}).status_code == 200
        yield client


def test_index_then_ask(client):
    reply = client.post("/api/ask", json={"text": "What is the monthly rent?"}).json()
    assert reply["passages"][0]["title"] == "lease.txt"
    assert reply["passages"][0]["group"] == "Alpha"
    assert reply["used_ai"] is False


def test_matter_filter(client):
    matters = {m["name"]: m["id"] for m in client.get("/api/status").json()["matters"]}
    query = {"text": "zebra monthly", "matters": [matters["Beta"]]}
    for ai in (True, False):
        passages = client.post("/api/ask", json={**query, "ai": ai}).json()["passages"]
        assert {p["group"] for p in passages} == {"Beta"}


def test_a_matter_that_is_gone_gives_an_error_and_not_another_matter(client):
    reply = client.post("/api/ask", json={"text": "rent", "matters": [9999]})
    assert reply.status_code == 409


@pytest.mark.parametrize(
    "headers",
    [
        {"Host": "evil.example"},
        {"Host": "evil.example:8765"},
        {"Origin": "https://evil.example"},
        {"Origin": "null"},
        {"Origin": "http://127.0.0.1:9999"},
        {"X-K-Ethical": "0"},
        {"Sec-Fetch-Site": "cross-site"},
    ],
)
def test_other_websites_are_refused(client, headers):
    assert client.post("/api/ask", json={"text": "rent"}, headers=headers).status_code == 403


def test_another_website_cannot_read_a_file(client):
    link = "/api/file?document=Alpha/lease.txt"
    assert client.get(link).status_code == 200
    assert client.get(link, headers={"Host": "evil.example"}).status_code == 403
    assert client.get(link, headers={"Sec-Fetch-Site": "cross-site"}).status_code == 403


def test_the_start_page_can_be_opened_from_a_link(client):
    link = {"Sec-Fetch-Site": "cross-site"}
    assert client.get("/", headers=link).status_code == 200
    assert client.get("/api/status", headers=link).status_code == 403
    assert client.get("/", headers={**link, "Host": "evil.example"}).status_code == 403


def test_only_indexed_files_can_be_opened(client, firm):
    (firm.parent / "secret.txt").write_text("outside")
    for name in ("../secret.txt", str(firm.parent / "secret.txt"), "Alpha/../../secret.txt", ""):
        assert client.get("/api/file", params={"document": name}).status_code == 404


def test_the_page_may_load_nothing_from_outside(client):
    page = client.get("/")
    assert "default-src 'none'" in page.headers["content-security-policy"]
    for path in ("/", "/static/app.js", "/static/style.css"):
        text = client.get(path).text
        assert "http://" not in text and "https://" not in text and "innerHTML" not in text


def test_folder_that_does_not_exist(client):
    reply = client.post("/api/index", json={"folder": "/no/such/folder"})
    assert reply.status_code == 400
    assert "is not a folder" in reply.json()["detail"]


def test_check_a_draft(client, monkeypatch):
    draft = {"file": ("draft.txt", b"See Ram Lal v. State of Punjab, 2024 INSC 11.")}
    assert client.post("/api/check", files=draft).status_code == 400  # no Supreme Court data yet
    with Store(settings.cases_db()) as store:
        Cases(store).add_metadata(
            [
                {
                    "title": "RAM LAL versus STATE OF PUNJAB",
                    "citation": "[2024] 2 S.C.R. 100",
                    "nc_display": "2024INSC11",
                    "path": "2024_2_100_110",
                    "decision_date": "01-02-2024",
                }
            ]
        )
    monkeypatch.setattr(citations, "decide_result", lambda e: Result.CASE_FOUND)
    (finding,) = client.post("/api/check", files=draft).json()["findings"]
    assert finding["result"] == "Case found, quote not checked"
    assert "RAM LAL" in finding["case"]
    assert client.post("/api/check", files={"file": ("a.exe", b"x")}).status_code == 400
