"""Тесты загрузки и валидации файлов (алгоритм 1)."""

import pytest
from docx import Document

from services.file_loader import FileLoadError, load_text


def _make_pdf(text: str) -> bytes:
    """Собрать минимальный одностраничный PDF с латинским текстом."""
    stream = f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET".encode("ascii")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
        b"/Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>",
        b"<< /Length %d >>\nstream\n%s\nendstream" % (len(stream), stream),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    data = b"%PDF-1.4\n"
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(data))
        data += b"%d 0 obj\n%s\nendobj\n" % (number, body)
    xref = len(data)
    data += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    data += b"".join(b"%010d 00000 n \n" % offset for offset in offsets)
    data += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (
        len(objects) + 1, xref,
    )
    return data


def test_reads_txt_in_utf8_and_cp1251(tmp_path):
    for name, encoding in (("utf8.txt", "utf-8-sig"), ("ansi.txt", "cp1251")):
        path = tmp_path / name
        path.write_bytes("Привет, мир!".encode(encoding))
        assert load_text(path) == "Привет, мир!"


def test_reads_docx_paragraphs_and_tables(tmp_path):
    path = tmp_path / "post.docx"
    document = Document()
    document.add_paragraph("Первый абзац")
    table = document.add_table(rows=1, cols=2)
    table.cell(0, 0).text = "левая"
    table.cell(0, 1).text = "правая"
    document.save(str(path))

    text = load_text(path)

    assert "Первый абзац" in text
    assert "левая правая" in text


def test_reads_pdf(tmp_path):
    path = tmp_path / "post.pdf"
    path.write_bytes(_make_pdf("Hello social network"))
    assert "Hello social network" in load_text(path)


def test_missing_file_raises(tmp_path):
    with pytest.raises(FileLoadError, match="не найден"):
        load_text(tmp_path / "absent.txt")


def test_unsupported_extension_raises(tmp_path):
    path = tmp_path / "image.png"
    path.write_bytes(b"data")
    with pytest.raises(FileLoadError, match="не поддерживается"):
        load_text(path)


def test_empty_and_blank_files_raise(tmp_path):
    empty = tmp_path / "empty.txt"
    empty.write_bytes(b"")
    blank = tmp_path / "blank.txt"
    blank.write_text("  \n\t ", encoding="utf-8")
    with pytest.raises(FileLoadError, match="пуст"):
        load_text(empty)
    with pytest.raises(FileLoadError, match="нет текста"):
        load_text(blank)


@pytest.mark.filterwarnings("ignore")
def test_corrupted_files_raise(tmp_path):
    for name in ("broken.docx", "broken.pdf"):
        path = tmp_path / name
        path.write_bytes(b"this is not a real document")
        with pytest.raises(FileLoadError, match="повреждён"):
            load_text(path)
