import base64
import io
import zipfile

import pytest
from fastapi import HTTPException

from services import db, documents, ezra


def _docx(*paragraphs):
    body = "".join(f"<w:p><w:r><w:t>{p}</w:t></w:r></w:p>" for p in paragraphs)
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr("word/document.xml", f'<w:document xmlns:w="x"><w:body>{body}</w:body></w:document>')
    return out.getvalue()


def test_word_document_text():
    assert documents.from_file("faq.docx", _docx("Q: When do gates open?", "A: 5 am &amp; daily.")) == "Q: When do gates open?\nA: 5 am & daily."


def _pdf_with_link():
    """A page reading "Confirm details using the Records sheet today." where "Records sheet" links to a Google Sheet."""
    words = "BT /F1 12 Tf 10 50 Td (Confirm details using the) Tj ET BT /F1 12 Tf 175 50 Td (Records sheet) Tj ET BT /F1 12 Tf 255 50 Td (today.) Tj ET"
    objs = ["<</Type/Catalog/Pages 2 0 R>>", "<</Type/Pages/Kids[3 0 R]/Count 1>>",
            "<</Type/Page/Parent 2 0 R/MediaBox[0 0 400 100]/Resources<</Font<</F1 4 0 R>>>>/Contents 5 0 R/Annots[6 0 R]>>",
            "<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>",
            f"<</Length {len(words)}>>stream\n{words}\nendstream",
            "<</Type/Annot/Subtype/Link/Rect[172 45 252 62]/A<</S/URI/URI(https://docs.google.com/spreadsheets/d/SHEET1)>>>>"]
    body, offsets = b"%PDF-1.4\n", []
    for n, o in enumerate(objs, 1):
        offsets.append(len(body))
        body += f"{n} 0 obj {o} endobj\n".encode()
    xref = len(body)
    body += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode() + b"".join(f"{o:010} 00000 n \n".encode() for o in offsets)
    return body + f"trailer <</Size {len(objs) + 1}/Root 1 0 R>>\nstartxref\n{xref}\n%%EOF".encode()


def test_links_keep_their_address():
    # a link whose words differ from its address keeps the address beside the words, so Ezra can give it out
    assert "Records sheet (https://docs.google.com/spreadsheets/d/SHEET1)" in documents.from_file("coc.pdf", _pdf_with_link())
    rels = '<Relationships><Relationship Id="rId5" Type="hyperlink" Target="https://x.org/a?b=1&amp;c=2" TargetMode="External"/></Relationships>'
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr("word/document.xml", '<w:document><w:body><w:p><w:r><w:t xml:space="preserve">Confirm using the </w:t></w:r>'
                   '<w:hyperlink r:id="rId5"><w:r><w:t>Records sheet</w:t></w:r></w:hyperlink></w:p></w:body></w:document>')
        z.writestr("word/_rels/document.xml.rels", rels)
    assert documents.from_file("coc.docx", out.getvalue()) == "Confirm using the Records sheet (https://x.org/a?b=1&c=2)"
    page = ('<p>Pay via <a href="https://paystack.shop/pay/x">Paystack</a>. Map: <a href="https://www.google.com/url?q=https://bit.ly/map&amp;sa=D">'
            'the map</a>. Site: <a href="https://joincci.org">https://joincci.org</a> <a href="#top">top</a></p>')
    assert documents._tidy(documents._html(page)) == ("Pay via Paystack (https://paystack.shop/pay/x). Map: the map (https://bit.ly/map). "
                                                      "Site: https://joincci.org top")


def test_pdf_text():
    from pypdf import PdfWriter
    w, out = PdfWriter(), io.BytesIO()
    w.add_blank_page(100, 100)
    w.write(out)
    with pytest.raises(HTTPException) as e:  # a scanned page has no text to read
        documents.from_file("scan.pdf", out.getvalue())
    assert "no text" in e.value.detail


def test_pdf_words_placed_one_by_one_become_sentences():
    assert documents._page(" \nWhen\n \ndo\n \ngates\n \nopen?\n") == "When do gates open?"
    assert documents._page("When do gates open?\nAt 5 am daily.") == "When do gates open?\nAt 5 am daily."


def test_unknown_file_type_is_refused():
    with pytest.raises(HTTPException) as e:
        documents.from_file("photo.jpg", b"x")
    assert e.value.status_code == 400


class _Resp:
    def __init__(self, url, status=200, ctype="text/plain", body=b"Gates open at 5 am daily, all week."):
        self.url, self.status_code, self.headers, self.content = url, status, {"content-type": ctype}, body


@pytest.fixture
def online(monkeypatch):
    """Outside addresses count as public without a real DNS lookup."""
    monkeypatch.setattr(documents, "_public", lambda url: None)


def test_google_doc_link_is_read_as_text(monkeypatch, online):
    seen = []
    monkeypatch.setattr(documents, "_get", lambda url: seen.append(url) or _Resp(url))
    assert documents.from_url("https://docs.google.com/document/d/ABC123/edit?tab=t.0") == "Gates open at 5 am daily, all week."
    assert seen == ["https://docs.google.com/document/d/ABC123/export?format=html"]  # html keeps the links


def test_private_google_link_says_so(monkeypatch, online):
    monkeypatch.setattr(documents, "_get", lambda url: _Resp("https://accounts.google.com/v3/signin?continue=x", ctype="text/html"))
    with pytest.raises(HTTPException) as e:
        documents.from_url("https://docs.google.com/spreadsheets/d/XYZ/edit#gid=0")
    assert "private" in e.value.detail and "Anyone with the link" in e.value.detail


def test_google_link_not_found_may_be_private(monkeypatch, online):
    monkeypatch.setattr(documents, "_get", lambda url: _Resp(url, status=404))
    with pytest.raises(HTTPException) as e:
        documents.from_url("https://docs.google.com/document/d/NOPE/edit")
    assert "private" in e.value.detail


def test_web_page_text(monkeypatch, online):
    page = b"<html><script>x()</script><p>Gates&nbsp;open at 5 am daily, all week.</p></html>"
    monkeypatch.setattr(documents, "_get", lambda url: _Resp(url, ctype="text/html", body=page))
    assert documents.from_url("https://example.org/faq") == "Gates open at 5 am daily, all week."


def test_blocked_addresses():
    for bad in ["ftp://example.org/x", "http://127.0.0.1/admin", "http://localhost:8000/", "not a link"]:
        with pytest.raises(HTTPException):
            documents.from_url(bad)


def test_compare_lists_only_new_and_changed_entries(monkeypatch):
    entries = [{"id": "k1", "source": "General FAQ", "section": "Times", "question": "When do gates open?", "answer": "5 am."},
               {"id": "k2", "source": "General FAQ", "section": "Times", "question": "When does it end?", "answer": "9 pm."}]
    reply = '''Here you go:
[{"k": 1, "section": "Times", "question": "When do gates open?", "answer": "4 am."},
 {"k": 2, "section": "Times", "question": "When does it end?", "answer": "9 pm."},
 {"k": null, "section": "Food", "question": "Is food sold?", "answer": "Yes, at the food court."},
 {"k": 99, "section": "", "question": "", "answer": "broken"}]'''
    monkeypatch.setattr(ezra, "_ask_models", lambda s, m, **kw: reply)
    got = ezra.compare("doc text", entries)
    assert got == [
        {"id": "k1", "source": "General FAQ", "section": "Times", "question": "When do gates open?", "answer": "4 am.", "old_question": "When do gates open?", "old_answer": "5 am."},
        {"id": None, "source": "", "section": "Food", "question": "Is food sold?", "answer": "Yes, at the food court.", "old_question": "", "old_answer": ""},
    ]
    monkeypatch.setattr(ezra, "_ask_models", lambda s, m, **kw: None)
    with pytest.raises(RuntimeError):
        ezra.compare("doc text", entries)


def test_compare_says_when_ai_credit_has_run_out(monkeypatch):
    import httpx
    url = "https://openrouter.ai/api/v1/chat/completions"
    monkeypatch.setattr(ezra, "_providers", lambda: [(url, "key", "model-a"), (url, "key", "model-b")])
    monkeypatch.setattr(ezra.httpx, "post", lambda *a, **kw: httpx.Response(402, request=httpx.Request("POST", url)))
    ezra.reset()
    with pytest.raises(RuntimeError, match="credit"):
        ezra.compare("doc text", [])
    ezra.reset()


def test_import_route(client, admin, monkeypatch):
    db.insert("knowledge", {"source": "General FAQ", "section": "", "question": "When do gates open?", "answer": "5 am."})
    monkeypatch.setattr(ezra, "_ask_models", lambda s, m, **kw: '[{"k": null, "section": "", "question": "Is food sold?", "answer": "Yes."}]')
    data = base64.b64encode(_docx("Is food sold?", "Yes, at the food court.")).decode()
    r = client.post("/admin/knowledge/import", json={"filename": "faq.docx", "data": data}, headers=admin)
    assert r.status_code == 200 and [c["question"] for c in r.json()["changes"]] == ["Is food sold?"]
    assert len(db.select("knowledge")) == 1  # nothing is saved until the lead applies it
    assert client.post("/admin/knowledge/import", json={}, headers=admin).status_code == 422
