"""Cuts PDFs into pieces that are small enough to search."""

import json
from datetime import date
from pathlib import Path

from pydantic import BaseModel
from pypdf import PdfReader

CHUNK_CHARACTERS = 600
OVERLAP_CHARACTERS = 100


class Chunk(BaseModel):
    document_id: str
    title: str
    version: int
    # The day a newer version replaced it, or None if it is still in force.
    superseded_on: date | None
    # Which analysts may read it. Search does not use this until milestone 14.
    region: str
    page: int
    text: str
    # The whole page that the text was cut from.
    page_text: str


def read_chunks(folder: Path) -> list[Chunk]:
    """Read every PDF listed in index.json. A chunk never crosses a page, so it can be cited."""
    chunks = []
    for document in json.loads((folder / "index.json").read_text()):
        reader = PdfReader(folder / f"{document['id']}.pdf")
        for page_number, page in enumerate(reader.pages, start=1):
            page_text = page.extract_text()
            chunks += [
                Chunk(
                    document_id=document["id"],
                    title=document["title"],
                    version=document["version"],
                    superseded_on=document["superseded_on"],
                    region=document["region"],
                    page=page_number,
                    text=text,
                    page_text=page_text,
                )
                for text in split_text(page_text)
            ]
    return chunks


def split_text(text: str) -> list[str]:
    """Fixed-size pieces that overlap a little, so a sentence on a border is not lost."""
    pieces = []
    start = 0
    while start < len(text):
        pieces.append(text[start : start + CHUNK_CHARACTERS])
        if start + CHUNK_CHARACTERS >= len(text):
            break
        start += CHUNK_CHARACTERS - OVERLAP_CHARACTERS
    return pieces
