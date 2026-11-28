"""Decoding of text uploads (TXT / Markdown / CSV).

Strategy (deliberately strict so binary files cannot pass as text):

1. A UTF-16 byte-order mark selects UTF-16 (little or big endian).
2. Otherwise the bytes must be valid UTF-8 (an optional UTF-8 BOM is removed).
3. Anything else is rejected; we do not guess legacy 8-bit encodings such as cp1252,
   because they decode arbitrary binary data without error.

Decoded text containing NUL characters is rejected as binary.
"""

import codecs

_UTF16_BOMS = (codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)
_UTF16_CODEC = "utf-16"
_UTF8_WITH_OPTIONAL_BOM_CODEC = "utf-8-sig"
_NUL = "\x00"


class TextDecodingError(ValueError):
    """The bytes are not acceptable text under the documented strategy."""


def decode_text(data: bytes) -> str:
    """Decode ``data`` per the module strategy or raise :class:`TextDecodingError`."""
    codec = _UTF16_CODEC if data.startswith(_UTF16_BOMS) else _UTF8_WITH_OPTIONAL_BOM_CODEC
    try:
        text = data.decode(codec)
    except UnicodeDecodeError:
        raise TextDecodingError("File is not valid UTF-8 (or BOM-marked UTF-16) text") from None
    if _NUL in text:
        raise TextDecodingError("File appears to be binary, not text")
    return text
