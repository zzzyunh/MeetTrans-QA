from .base import section


class PDFLoader:
    def load(self, path):
        from pypdf import PdfReader
        return [section(path, page.extract_text() or "", page=index)
                for index, page in enumerate(PdfReader(path).pages, 1)]
