"""Turns the synthetic company documents into labelled PDFs."""

from datetime import UTC, date, datetime
from pathlib import Path
from typing import Literal

import yaml
from fpdf import FPDF
from fpdf.enums import XPos, YPos
from pydantic import BaseModel, ConfigDict

LABEL = "SYNTHETIC DOCUMENT. Written for a demo about a fictional company, Verde Market."
PAGE_BREAK = "<!-- page -->"


class DocumentInfo(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    title: str
    type: Literal["policy", "agreement", "glossary", "faq", "incident", "monthly_review"]
    version: int
    effective_from: date
    superseded_on: date | None
    # Who may read it: everyone, or only analysts of one region.
    region: Literal["all", "north", "south"]


class Document(BaseModel):
    info: DocumentInfo
    # A small subset of Markdown: "## " headings, tables, paragraphs and page breaks.
    body: str


class _LabelledPdf(FPDF):
    """Repeats the synthetic label at the top of every page, and the page number below."""

    def header(self) -> None:
        self.set_font("Helvetica", "B", 8)
        self.cell(0, 6, LABEL, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        self.ln(4)

    def footer(self) -> None:
        self.set_y(-15)
        self.set_font("Helvetica", size=8)
        self.cell(0, 6, f"Page {self.page_no()}")


def read_documents(folder: Path) -> list[Document]:
    documents = []
    for path in sorted(folder.glob("*.md")):
        _, front_matter, body = path.read_text().split("---\n", 2)
        documents.append(Document(info=yaml.safe_load(front_matter), body=body))
    return documents


def render_pdf(document: Document) -> bytes:
    info = document.info
    pdf = _LabelledPdf()
    pdf.set_title(info.title)
    # A fixed date makes the same document give the same file every time.
    pdf.set_creation_date(datetime.combine(info.effective_from, datetime.min.time(), tzinfo=UTC))
    pdf.set_auto_page_break(auto=True, margin=20)
    pdf.add_page()

    _paragraph(pdf, info.title, size=18, style="B")
    dates = f"Version {info.version}. Effective from {info.effective_from}."
    if info.superseded_on:
        dates += f" Replaced on {info.superseded_on}."
    _paragraph(pdf, dates)

    for number, page in enumerate(document.body.split(PAGE_BREAK)):
        if number > 0:
            pdf.add_page()
        for block in page.strip().split("\n\n"):
            _render_block(pdf, block.strip())
    return bytes(pdf.output())


def _render_block(pdf: FPDF, block: str) -> None:
    if block.startswith("## "):
        heading, _, rest = block.partition("\n")
        _paragraph(pdf, heading.removeprefix("## "), size=13, style="B")
        if rest:
            _render_block(pdf, rest)
    elif block.startswith("|"):
        rows = [[cell.strip() for cell in line.strip("|").split("|")] for line in block.split("\n")]
        pdf.set_font("Helvetica", size=10)
        # rows[1] is the |---|---| line under the header.
        with pdf.table([rows[0], *rows[2:]], text_align="LEFT"):
            pass
        pdf.ln(4)
    else:
        _paragraph(pdf, block)


def _paragraph(pdf: FPDF, text: str, size: int = 11, style: Literal["", "B"] = "") -> None:
    pdf.set_font("Helvetica", style, size)
    pdf.multi_cell(0, size * 0.5, text, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.ln(3)


def save_documents(documents: list[Document], folder: Path) -> None:
    """Write one PDF each, plus index.json with the details that search filters will use."""
    folder.mkdir(parents=True, exist_ok=True)
    for old_file in folder.glob("*.pdf"):
        old_file.unlink()
    for document in documents:
        (folder / f"{document.info.id}.pdf").write_bytes(render_pdf(document))
    entries = ",\n".join("  " + document.info.model_dump_json() for document in documents)
    (folder / "index.json").write_text(f"[\n{entries}\n]\n")
