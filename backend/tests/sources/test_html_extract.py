"""HTML → text extraction for website sources (pure unit tests)."""

from app.ingestion.html_extract import extract_text, is_html


def test_extracts_title_and_readable_text_without_chrome() -> None:
    html = b"""<!doctype html><html><head><title> RAGForge   Docs </title>
    <style>.x{color:red}</style><script>alert('x')</script></head>
    <body><nav>Home | About</nav><header><h1>Getting started</h1></header>
    <p>RAGForge builds <b>RAG</b> assistants &amp; flows.</p>
    <div hidden><p>hidden text</p></div>
    <ul><li>Upload</li><li>Ask</li></ul>
    <form><button>Send</button></form><footer>(c) 2026</footer></body></html>"""
    page = extract_text(html, "text/html; charset=utf-8")
    assert page.title == "RAGForge Docs"
    assert "# Getting started" in page.text
    assert "RAGForge builds RAG assistants & flows." in page.text
    assert "- Upload\n- Ask" in page.text
    for dropped in ("alert", "color:red", "Home | About", "hidden text", "Send", "(c) 2026"):
        assert dropped not in page.text


def test_charset_from_meta_and_preformatted_text() -> None:
    html = '<meta charset="iso-8859-1"><p>caf\xe9</p><pre>a\n  b</pre>'.encode("iso-8859-1")
    page = extract_text(html, "text/html")
    assert "café" in page.text
    assert "a\nb" in page.text  # <pre> keeps its line breaks (indentation is normalized)


def test_plain_text_is_kept_and_untitled() -> None:
    page = extract_text(b"# Notes\n\n\n\nline", "text/plain")
    assert page.title is None
    assert page.text == "# Notes\n\nline"
    assert is_html("text/html; charset=utf-8")
    assert not is_html("text/markdown")


def test_empty_page_has_no_text() -> None:
    page = extract_text(b"<html><body><script>x()</script></body></html>", "text/html")
    assert page.text == ""
