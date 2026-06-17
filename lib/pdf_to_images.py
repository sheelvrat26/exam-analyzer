import base64
from pathlib import Path
import fitz


def pdf_to_b64_pngs(pdf_path, dpi=150):
    doc = fitz.open(str(pdf_path))
    images = []
    zoom = dpi / 72
    matrix = fitz.Matrix(zoom, zoom)
    for page in doc:
        pix = page.get_pixmap(matrix=matrix)
        png_bytes = pix.tobytes("png")
        images.append(base64.b64encode(png_bytes).decode("ascii"))
    doc.close()
    return images


def pdf_page_count(pdf_path):
    doc = fitz.open(str(pdf_path))
    n = doc.page_count
    doc.close()
    return n
