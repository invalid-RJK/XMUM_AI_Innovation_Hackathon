"""Write sample syllabus files shaped like references/syllabus-document-template.png.

Used by tests and handy for trying the upload flow:
    python -m app.seed.sample_syllabus_files   (writes to src/backend/sample-syllabi/)
"""

from pathlib import Path

from docx import Document
from docx.shared import Pt

from app.services.export.syllabus_pdf_writer import build_pdf

SAMPLE = {
    "code": "CSC201",
    "name": "Data Structures and Algorithms",
    "location": "Block B2, Lecture Hall 3",
    "semester": "Semester 2026/09",
    "classes": "2 classes per week, 90 minutes each",
    "purpose": "Teach the core data structures and algorithm design techniques used in software development, with an emphasis on analysing efficiency.",
    "objectives": [
        "Analyse algorithms with asymptotic notation",
        "Implement lists, trees, heaps and hash tables",
        "Design graph algorithms for practical problems",
    ],
    "texts": ["Cormen et al. Introduction to Algorithms (4th ed.)"],
    "weeks": [
        ("7 Sep 2026", "Overview of Topic: Algorithm Analysis", "Homework: Read ch. 1-2", ""),
        ("14 Sep 2026", "Arrays and Linked Lists", "Homework: List exercises", "Due: Lab 1"),
        ("21 Sep 2026", "Stacks and Queues", "Homework: Queue simulation", "Due: Lab 2"),
        ("28 Sep 2026", "Recursion and Sorting", "Homework: Sorting lab", "Due: Assignment 1 + Quiz 1"),
        ("5 Oct 2026", "Binary Search Trees", "Homework: BST implementation", "Due: Lab 3"),
        ("12 Oct 2026", "Balanced Trees", "Homework: AVL exercises", "Due: Assignment 2 + Lab 4 + Midterm exam"),
        ("19 Oct 2026", "Heaps and Priority Queues", "Homework: Heap lab", ""),
        ("26 Oct 2026", "Hash Tables", "Homework: Hashing set", "Due: Lab 5"),
        ("2 Nov 2026", "Graphs: Representation and Search", "Homework: BFS/DFS lab", "Due: Project proposal + Quiz 2 + Lab 6"),
        ("9 Nov 2026", "Shortest Paths", "Homework: Dijkstra lab", ""),
        ("16 Nov 2026", "Minimum Spanning Trees", "Homework: MST exercises", "Due: Lab 7"),
        ("23 Nov 2026", "Dynamic Programming", "Homework: DP problem set", "Due: Assignment 3"),
        ("30 Nov 2026", "Greedy Algorithms", "Homework: Greedy set", ""),
        ("7 Dec 2026", "Revision", "Homework: Past papers", "Due: Final project"),
    ],
    "final_exam": "21 Dec 2026",
}


def write_sample_docx(path: Path) -> Path:
    doc = Document()
    title = doc.add_paragraph()
    run = title.add_run(f"{SAMPLE['code']} {SAMPLE['name']}")
    run.bold, run.font.size = True, Pt(20)
    doc.add_paragraph(SAMPLE["location"])
    doc.add_paragraph(SAMPLE["semester"])
    doc.add_paragraph(SAMPLE["classes"])
    doc.add_paragraph("Purpose of the Course")
    doc.add_paragraph(SAMPLE["purpose"])
    doc.add_paragraph("Specific Objectives")
    doc.add_paragraph("List here some specific objectives of this course.")
    for o in SAMPLE["objectives"]:
        doc.add_paragraph(o, style="List Bullet")
    doc.add_paragraph("Text")
    for t in SAMPLE["texts"]:
        doc.add_paragraph(t)
    doc.add_paragraph("Schedule of Topics")
    rows = SAMPLE["weeks"] + [(SAMPLE["final_exam"], "Final Exam", "", "")]
    table = doc.add_table(rows=len(rows), cols=2)
    table.style = "Table Grid"
    for (date, topic, homework, due), row in zip(rows, table.rows):
        row.cells[0].text = date
        row.cells[0].paragraphs[0].runs[0].bold = True
        body = row.cells[1]
        body.text = topic
        for line in (homework, due):
            if line:
                body.add_paragraph(line)
    path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(path))
    return path


def write_sample_pdf(path: Path) -> Path:
    # An ORIGINAL syllabus (homework and due lines in the week cells), drawn with the export layout.
    weeks = [{"week": i, "date": d, "topic": "\n".join(x for x in (t, h, u) if x)}
             for i, (d, t, h, u) in enumerate(SAMPLE["weeks"], 1)]
    document = {
        "courseName": f"{SAMPLE['code']} {SAMPLE['name']}",
        "location": SAMPLE["location"],
        "intake": "2026/09",
        "classesPerWeek": 2,
        "classMinutes": 90,
        "purpose": SAMPLE["purpose"],
        "objectives": SAMPLE["objectives"],
        "texts": SAMPLE["texts"],
        "weeks": weeks,
        "finalExam": SAMPLE["final_exam"],
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(build_pdf(document, approved=True, status="APPROVED"))
    return path


if __name__ == "__main__":
    out = Path(__file__).resolve().parents[2] / "sample-syllabi"
    print(write_sample_docx(out / "CSC201_syllabus.docx"))
    print(write_sample_pdf(out / "CSC201_syllabus.pdf"))
