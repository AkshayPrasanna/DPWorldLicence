"""Escaping for text that comes from the document (OCR output, model transcriptions).

Prompts wrap document text in tags such as <document> and <ocr_hints>. If that text could contain
its own closing tag it could end the data block early and pass the rest off as instructions. We
escape angle brackets so a literal "</document>" on a card is just harmless characters.
"""


def escape(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
