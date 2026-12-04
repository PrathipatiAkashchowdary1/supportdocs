"""PDF conversions are limited to a set number at a time; the rest wait or give up politely."""
import threading
import time

import pytest

from app.core.config import get_settings
from app.document_engine import pdf


@pytest.fixture(autouse=True)
def fresh_slots(monkeypatch):
    monkeypatch.setattr(pdf, "_slots", None)
    yield
    monkeypatch.setattr(pdf, "_slots", None)


def run_many(monkeypatch, n: int, limit: int) -> int:
    monkeypatch.setattr(get_settings(), "pdf_max_concurrent", limit)
    state = {"now": 0, "peak": 0}
    lock = threading.Lock()

    def fake(_d, _p):
        with lock:
            state["now"] += 1
            state["peak"] = max(state["peak"], state["now"])
        time.sleep(0.05)
        with lock:
            state["now"] -= 1

    monkeypatch.setattr(pdf, "_convert", fake)
    threads = [threading.Thread(target=pdf.convert_docx_to_pdf, args=("a.docx", "a.pdf")) for _ in range(n)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    return state["peak"]


def test_default_is_one_at_a_time(monkeypatch):
    assert run_many(monkeypatch, 5, 1) == 1


def test_limit_can_be_raised(monkeypatch):
    assert 1 < run_many(monkeypatch, 6, 2) <= 2


def test_busy_message_when_wait_runs_out(monkeypatch):
    monkeypatch.setattr(get_settings(), "pdf_max_concurrent", 1)
    monkeypatch.setattr(get_settings(), "pdf_queue_wait_seconds", 0)
    release = threading.Event()
    started = threading.Event()

    def slow(_d, _p):
        started.set()
        release.wait(2)

    monkeypatch.setattr(pdf, "_convert", slow)
    t = threading.Thread(target=pdf.convert_docx_to_pdf, args=("a.docx", "a.pdf"))
    t.start()
    assert started.wait(2)
    with pytest.raises(pdf.PdfConversionError, match="busy"):
        pdf.convert_docx_to_pdf("b.docx", "b.pdf")
    release.set()
    t.join()
    pdf.convert_docx_to_pdf("c.docx", "c.pdf")  # the slot was released, so this one runs (fake returns at once)


def test_slot_is_released_after_a_failure(monkeypatch):
    monkeypatch.setattr(get_settings(), "pdf_max_concurrent", 1)

    def boom(_d, _p):
        raise pdf.PdfConversionError("x")

    monkeypatch.setattr(pdf, "_convert", boom)
    for _ in range(2):
        with pytest.raises(pdf.PdfConversionError, match="x"):
            pdf.convert_docx_to_pdf("a.docx", "a.pdf")
