"""Internal framing only. Consume through EOF before accepting evidence."""

MAX_EVIDENCE_BYTES = 16_777_216
MAX_RECORD_BYTES = 2048


class FramingError(ValueError):
    """Fixed diagnostic without input values."""


def _read(reader, size):
    try:
        block = reader.read(size)
    except Exception:
        pass
    else:
        if type(block) is bytes and len(block) <= size:
            return block
    raise FramingError("READ")


def _decode(record):
    if b"\r" in record or record.startswith(b"\xef\xbb\xbf") or not record.strip(b" \t\n"):
        raise FramingError("FRAME")
    try:
        return record[:-1].decode("utf-8")
    except UnicodeDecodeError:
        pass
    raise FramingError("UTF8")


def iter_records(source):
    """Yield internal UTF-8 lines without LF from bytes or a bounded binary reader."""
    raw = type(source) is bytes
    if raw and len(source) > MAX_EVIDENCE_BYTES:
        raise FramingError("BYTE_LIMIT")
    total = 0
    pending = bytearray()
    while True:
        size = min(MAX_EVIDENCE_BYTES - total, MAX_RECORD_BYTES - len(pending)) + 1
        block = source[total:total + size] if raw else _read(source, size)
        if not block:
            if pending:
                raise FramingError("MISSING_LF")
            return
        start = 0
        while start < len(block):
            lf = block.find(b"\n", start)
            end = len(block) if lf < 0 else lf + 1
            total += end - start
            if total > MAX_EVIDENCE_BYTES:
                raise FramingError("BYTE_LIMIT")
            if len(pending) + end - start > MAX_RECORD_BYTES:
                raise FramingError("RECORD_LIMIT")
            pending.extend(block[start:end])
            start = end
            if lf >= 0:
                yield _decode(pending)
                pending.clear()
