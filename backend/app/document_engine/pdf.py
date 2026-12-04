import shutil
import subprocess
import tempfile
import threading
from pathlib import Path

from app.core.config import get_settings


class PdfConversionError(RuntimeError):
    pass


_slots_lock = threading.Lock()
_slots: tuple[int, threading.BoundedSemaphore] | None = None


def _conversion_slots() -> threading.BoundedSemaphore:
    """One semaphore shared by every request; rebuilt only if the configured limit changes."""
    global _slots
    limit = max(1, get_settings().pdf_max_concurrent)
    with _slots_lock:
        if _slots is None or _slots[0] != limit:
            _slots = (limit, threading.BoundedSemaphore(limit))
        return _slots[1]


def validate_pdf_data(pdf_data: bytes) -> None:
    if not pdf_data.startswith(b"%PDF-") or b"%%EOF" not in pdf_data[-4096:]:
        raise PdfConversionError("The PDF output is incomplete or invalid.")


def _find_soffice() -> str:
    candidates = (
        shutil.which("soffice"),
        shutil.which("libreoffice"),
        r"C:\Program Files\LibreOffice\program\soffice.exe",
        r"C:\Program Files (x86)\LibreOffice\program\soffice.exe",
    )

    for candidate in candidates:
        if candidate and Path(candidate).exists():
            return str(candidate)

    raise PdfConversionError(
        "LibreOffice (soffice) was not found. "
        "Install LibreOffice to generate PDFs."
    )


def convert_docx_to_pdf(docx_path: Path, pdf_path: Path) -> None:
    """Convert DOCX to PDF, running at most ``pdf_max_concurrent`` conversions at a time (others wait their turn)."""
    slots = _conversion_slots()
    if not slots.acquire(timeout=get_settings().pdf_queue_wait_seconds):
        raise PdfConversionError("The PDF converter is busy. Please try again in a minute.")
    try:
        _convert(docx_path, pdf_path)
    finally:
        slots.release()


def _convert(docx_path: Path, pdf_path: Path) -> None:
    """
    Convert DOCX to PDF using LibreOffice headlessly.

    A unique temporary LibreOffice user profile is created for every
    conversion so that:
      - corrupted/default user profiles are avoided
      - concurrent conversions do not share a profile
      - profile locking does not affect letter generation
    """
    docx_path = Path(docx_path).resolve()
    pdf_path = Path(pdf_path).resolve()

    if not docx_path.exists():
        raise PdfConversionError(
            f"Source DOCX does not exist: {docx_path}"
        )

    soffice = _find_soffice()

    with tempfile.TemporaryDirectory(
        prefix="hrms-libreoffice-"
    ) as tmp:

        tmp_dir = Path(tmp)
        output_dir = tmp_dir / "output"
        profile_dir = tmp_dir / "profile"

        output_dir.mkdir(parents=True, exist_ok=True)
        profile_dir.mkdir(parents=True, exist_ok=True)

        # Path.as_uri() correctly produces:
        # file:///C:/...
        profile_uri = profile_dir.as_uri()

        cmd = [
            soffice,
            "--headless",
            f"-env:UserInstallation={profile_uri}",
            "--convert-to",
            "pdf:writer_pdf_Export",
            "--outdir",
            str(output_dir),
            str(docx_path),
        ]

        try:
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=get_settings().soffice_timeout_seconds,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise PdfConversionError(
                "LibreOffice PDF conversion timed out."
            ) from exc
        except OSError as exc:
            raise PdfConversionError(
                f"Unable to start LibreOffice: {exc}"
            ) from exc

        produced = output_dir / f"{docx_path.stem}.pdf"

        if result.returncode != 0:
            raise PdfConversionError(
                "LibreOffice PDF conversion failed.\n"
                f"Exit code: {result.returncode}\n"
                f"stdout: {result.stdout.strip()}\n"
                f"stderr: {result.stderr.strip()}"
            )

        if not produced.exists():
            raise PdfConversionError(
                "LibreOffice completed but did not create the PDF.\n"
                f"stdout: {result.stdout.strip()}\n"
                f"stderr: {result.stderr.strip()}"
            )

        pdf_path.parent.mkdir(parents=True, exist_ok=True)

        shutil.copy2(produced, pdf_path)

        if not pdf_path.exists() or pdf_path.stat().st_size == 0:
            raise PdfConversionError(
                "PDF was reported as generated but the output file is empty."
            )