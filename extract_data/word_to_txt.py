import os
from docx import Document
from docx.table import Table, _Cell
from docx.text.paragraph import Paragraph
from docx.oxml.ns import qn
import comtypes.client
import tempfile
from PyPDF2 import PdfReader

class DocxTableExtractor:
    def __init__(self, folder_path: str):
        self.folder_path = folder_path
        self.tables_by_type = {}

    def _iter_block_items(self, doc):
        for child in doc.element.body.iterchildren():
            if child.tag == qn('w:p'):
                yield Paragraph(child, doc)
            elif child.tag == qn('w:tbl'):
                yield Table(child, doc)

    def _extract_text_from_cell(self, cell: _Cell) -> str:
        texts = []
        for child in cell._element:
            if child.tag == qn('w:tbl'):
                nested_table = Table(child, cell)
                for row in nested_table.rows:
                    row_text = " | ".join(inner_cell.text.strip() for inner_cell in row.cells)
                    texts.append("[Nested] " + row_text)
            elif child.tag == qn('w:p'):
                para = Paragraph(child, cell)
                if para.text.strip():
                    texts.append(para.text.strip())
        return "\n".join(texts)

    def _table_to_text_with_nested(self, table: Table) -> str:
        lines = []
        for row in table.rows:
            cells = [self._extract_text_from_cell(cell) for cell in row.cells]
            line = " | ".join(cells)
            lines.append(line)
        return "\n".join(lines)

    def _classify_tables(self, doc):
        self.tables_by_type = {
            "main_content": [],
            "logical_definitions": [],
            "xmit_definitions": []
        }
        current_section = None
        start_keywords = ['Procedure', 'Start of routine', 'Functional Requirements']

        for block in self._iter_block_items(doc):
            if isinstance(block, Paragraph):
                text = block.text.strip().lower()
                if any(keyword.lower() in text for keyword in start_keywords):
                    current_section = "main"
                elif "logical definition" in text:
                    current_section = "logical"
                elif "xmit definition" in text:
                    current_section = "xmit"
            elif isinstance(block, Table):
                if current_section == "main":
                    self.tables_by_type["main_content"].append(block)
                elif current_section == "logical":
                    self.tables_by_type["logical_definitions"].append(block)
                elif current_section == "xmit":
                    self.tables_by_type["xmit_definitions"].append(block)

    def _save_tables_to_txt(self, doc: Document, txt_path: str):
        self._classify_tables(doc)
        with open(txt_path, "w", encoding="utf-8") as f:
            for table in self.tables_by_type["main_content"]:
                f.write(self._table_to_text_with_nested(table))
                f.write("\n")
            if self.tables_by_type["logical_definitions"]:
                f.write("\n-----\nLogical Definitions\n")
                for table in self.tables_by_type["logical_definitions"]:
                    f.write(self._table_to_text_with_nested(table))
                    f.write("\n")
            if self.tables_by_type["xmit_definitions"]:
                f.write("\n-----\nXMIT Definitions\n")
                for table in self.tables_by_type["xmit_definitions"]:
                    f.write(self._table_to_text_with_nested(table))
                    f.write("\n")
        print(f"[✓] Saved: {txt_path}")

    def _convert_doc_to_docx(self, doc_path: str) -> str:
        """Convert .doc to .docx and flatten numbering into visible text."""
        print(f"[i] Converting: {doc_path}")
        word = comtypes.client.CreateObject('Word.Application')
        word.Visible = False
        doc = word.Documents.Open(doc_path)
        # Cập nhật toàn bộ trường và định dạng heading
        doc.Select()
        word.Selection.WholeStory()
        word.Selection.Range.ListFormat.ConvertNumbersToText()
        docx_path = doc_path + "x"  # abc.doc → abc.docx
        doc.SaveAs(docx_path, FileFormat=16)
        doc.Close()
        word.Quit()
        return docx_path

    def _convert_doc_to_pdf_and_extract_text(self, doc_path: str) -> str:
        print(f"[i] Converting DOC to PDF for better text fidelity: {doc_path}")
        word = comtypes.client.CreateObject('Word.Application')
        word.Visible = False
        doc = word.Documents.Open(doc_path)
        # Lưu thành PDF
        pdf_path = tempfile.mktemp(suffix=".pdf")
        doc.ExportAsFixedFormat(pdf_path, ExportFormat=17)  # 17 = wdExportFormatPDF
        doc.Close()
        word.Quit()
        # Đọc nội dung PDF
        reader = PdfReader(pdf_path)
        full_text = "\n".join(page.extract_text() for page in reader.pages if page.extract_text())
        return full_text

    def process_folder(self):
        for filename in os.listdir(self.folder_path):
            file_path = os.path.join(self.folder_path, filename)
            # Handle .doc conversion
            if filename.lower().endswith(".doc") and not filename.lower().endswith(".docx"):
                try:
                    file_path = self._convert_doc_to_pdf_and_extract_text(file_path)
                    filename = os.path.basename(file_path)  # update to new .docx
                except Exception as e:
                    print(f"[!] Failed to convert {filename}: {e}")
                    continue
            if filename.lower().endswith(".docx"):
                doc = Document(file_path)
                txt_filename = os.path.splitext(filename)[0] + ".txt"
                txt_path = os.path.join(self.folder_path, txt_filename)
                self._save_tables_to_txt(doc, txt_path)

# ======== USAGE ========
# if __name__ == "__main__":
#     folder_input = r"F:\REPO\chrysler\datas\temps\test - Copy"
#     extractor = DocxTableExtractor(folder_input)
#     extractor.process_folder()
