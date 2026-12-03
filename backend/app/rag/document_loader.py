from io import BytesIO

def extract(filename,blob):
    extension=filename.lower().rsplit('.',1)[-1]
    if extension=='txt':return blob.decode('utf-8-sig')
    if extension=='pdf':
        from pypdf import PdfReader
        return '\n'.join(page.extract_text() or '' for page in PdfReader(BytesIO(blob)).pages)
    if extension=='docx':
        from docx import Document
        return '\n'.join(p.text for p in Document(BytesIO(blob)).paragraphs)
    raise ValueError('Supported extensions: pdf, docx, txt')
