import io
from pathlib import Path

from docx import Document

from app.seed.sample_syllabus_files import SAMPLE, write_sample_docx, write_sample_pdf
from app.services.export.syllabus_docx_writer import build_docx
from app.services.export.syllabus_pdf_writer import build_pdf
from app.services.ingest.document_text_extractor import extract_document
from app.services.ingest.syllabus_structure_parser import parse_syllabus
from app.services.proposal.assessment_plan import add_assessment_plan
from app.services.proposal.schedule_proposer import base_document
from app.services.storage.file_storage import LocalFileStorage, StorageError, get_storage


def _check_parsed(parsed):
    assert parsed.code == "CSC201"
    assert parsed.name == "Data Structures and Algorithms"
    assert parsed.location.startswith("Block B2")
    assert len(parsed.plan) == 14
    assert parsed.plan[0]["topic"] == "Overview of Topic: Algorithm Analysis"
    assert parsed.plan[5]["due"] == "Assignment 2 + Lab 4 + Midterm exam"
    assert parsed.plan[5]["hours"] > parsed.plan[6]["hours"]
    assert parsed.objectives == SAMPLE["objectives"]
    assert parsed.final_exam_label == "21 Dec 2026"
    assert (parsed.classes_per_week, parsed.class_minutes) == (2, 90)


def test_parse_docx(tmp_path: Path):
    parsed = parse_syllabus(extract_document(write_sample_docx(tmp_path / "s.docx").read_bytes(), ".docx"), "s.docx")
    _check_parsed(parsed)
    assert parsed.purpose.startswith("Teach the core")


def test_parse_pdf(tmp_path: Path):
    parsed = parse_syllabus(extract_document(write_sample_pdf(tmp_path / "s.pdf").read_bytes(), ".pdf"), "s.pdf")
    _check_parsed(parsed)


def test_docx_export_edits_the_original_in_place(tmp_path: Path, catalog_course):
    source = write_sample_docx(tmp_path / "orig.docx")
    parsed = parse_syllabus(extract_document(source.read_bytes(), ".docx"))
    course = catalog_course("SOF106")
    course.code, course.name, course.plan = "CSC201", parsed.name, parsed.plan
    get_storage().put("uploads/test-orig.docx", source.read_bytes())
    course.source_kind, course.source_key = "docx", "uploads/test-orig.docx"

    document = base_document(course, "2026/09")
    document["weeks"][5]["due"] = "Lab 4 + Midterm exam"
    document["weeks"][6]["due"] = "Assignment 2"
    add_assessment_plan(document, course, [{"item": "Assignment 2", "fromWeek": 6, "toWeek": 7}])

    out = Document(io.BytesIO(build_docx(document, course, approved=True, status="APPROVED")))
    original = Document(str(source)).tables[0]
    table = out.tables[0]
    assert table.rows[5].cells[1].text.splitlines() == [
        "Balanced Trees", "Assignment: Lab 4 (16 Oct 2026)", "Midterm: Midterm exam (14 Oct 2026)"]
    assert table.rows[6].cells[1].text.splitlines() == ["Heaps and Priority Queues", "Assignment: Assignment 2 (23 Oct 2026)"]
    assert table.rows[0].cells[1].text == "Overview of Topic: Algorithm Analysis"  # homework line dropped
    # the cell keeps the original paragraph style
    assert table.rows[5].cells[1].paragraphs[1].style.name == original.rows[5].cells[1].paragraphs[1].style.name
    assert out.paragraphs[0].text.startswith("CSC201")  # original header kept, no draft banner
    texts = [p.text for p in out.paragraphs]
    assert "Assessment Schedule" in texts and "2 classes per week, 90 minutes each" in texts
    schedule = out.tables[-1]
    assert len(schedule.rows) == len(document["assessments"])
    assert schedule.rows[-1].cells[1].text.startswith("Final Exam\nScope: Week 2:")


def test_draft_banner_and_template_render(catalog_course):
    course = catalog_course("SOF106")
    document = base_document(course, "2026/09")
    add_assessment_plan(document, course, [])
    out = Document(io.BytesIO(build_docx(document, course, approved=False, status="DEPT_REVIEW")))
    assert out.paragraphs[0].text.startswith("DRAFT")
    assert len(out.tables[0].rows) == 15  # 14 weeks + final exam
    assert len(out.tables[1].rows) == 11  # 10 deliverables + final exam
    assert "2 classes per week, 90 minutes each" in [p.text for p in out.paragraphs]
    pdf = build_pdf(document, approved=False, status="DEPT_REVIEW")
    assert pdf.startswith(b"%PDF") and len(pdf) > 2000


def test_local_storage_rejects_path_traversal(tmp_path: Path):
    store = LocalFileStorage(tmp_path)
    store.put("uploads/a.docx", b"x")
    assert store.get("uploads/a.docx") == b"x" and store.exists("uploads/a.docx")
    assert store.get("uploads/missing.docx") is None
    for bad in ("../x", "/etc/passwd", "uploads/../../x", ""):
        try:
            store.get(bad)
        except StorageError:
            continue
        raise AssertionError(f"accepted {bad!r}")


def test_blob_storage_uses_private_access(monkeypatch):
    """No network: the SDK functions are replaced by an in-memory fake."""
    from types import SimpleNamespace

    from vercel.blob import errors

    from app.services.storage.file_storage import VercelBlobStorage

    store, calls = {}, []

    def put_blob(path, data, **kw):
        calls.append(kw)
        store[path] = data

    def get_blob(path, *, access):
        assert access == "private"
        if path not in store:
            raise errors.BlobNotFoundError.__new__(errors.BlobNotFoundError)
        return SimpleNamespace(body=store[path])

    def head_blob(path):
        if path not in store:
            raise errors.BlobNotFoundError.__new__(errors.BlobNotFoundError)

    storage = VercelBlobStorage()
    monkeypatch.setattr(storage, "blob", SimpleNamespace(put_blob=put_blob, get_blob=get_blob, head_blob=head_blob,
                                                         delete_blob=lambda p: store.pop(p, None)))
    storage.put("uploads/a.pdf", b"%PDF", "application/pdf")
    assert calls[0]["access"] == "private" and calls[0]["allow_overwrite"] and not calls[0]["add_random_suffix"]
    assert storage.get("uploads/a.pdf") == b"%PDF" and storage.exists("uploads/a.pdf")
    storage.delete("uploads/a.pdf")
    assert storage.get("uploads/a.pdf") is None and not storage.exists("uploads/a.pdf")
