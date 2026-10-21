from .base import section


class DOCXLoader:
    def load(self, path):
        from docx import Document
        from docx.oxml.ns import qn
        from docx.text.paragraph import Paragraph
        from docx.table import Table
        document = Document(path)
        result, lines, heading = [], [], None
        for element in document.element.body:
            if element.tag == qn("w:p"):
                paragraph = Paragraph(element, document)
                if paragraph.style and paragraph.style.name.startswith("Heading"):
                    if lines:
                        result.append(section(path, "\n".join(lines), heading=heading))
                    heading, lines = paragraph.text, [paragraph.text]
                else:
                    lines.append(paragraph.text)
            elif element.tag == qn("w:tbl"):
                lines.extend(" | ".join(cell.text for cell in row.cells)
                             for row in Table(element, document).rows)
        if lines:
            result.append(section(path, "\n".join(lines), heading=heading))
        return result
