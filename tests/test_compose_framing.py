import unittest

from ctm.compose_framing import (
    MAX_EVIDENCE_BYTES,
    MAX_RECORD_BYTES,
    FramingError,
    iter_records,
)


class Reader:
    def __init__(self, data, step=4096):
        self.data = data
        self.step = step
        self.pos = 0
        self.last = 0

    def read(self, size):
        self.last = self.pos
        block = self.data[self.pos:self.pos + min(size, self.step)]
        self.pos += len(block)
        return block


class FramingTests(unittest.TestCase):
    def denied(self, data, code):
        with self.assertRaises(FramingError) as caught:
            for _ in iter_records(data):
                pass
        self.assertEqual(caught.exception.args, (code,))
        self.assertIsNone(caught.exception.__context__)

    def test_records(self):
        for size in (2047, 2048):
            line = b"x" * (size - 1)
            self.assertEqual(list(iter_records(line + b"\n")), [line.decode()])

    def test_record_stop(self):
        for step in (1, 23, 4096):
            reader = Reader(b"x" * 2048 + b"\nmore\n", step)
            self.denied(reader, "RECORD_LIMIT")
            self.assertEqual(reader.pos, 2049)
            self.assertLess(reader.last, 2049)

    def test_split(self):
        for step in (1, 2, 3, 4096):
            data = "a\n\u00f6\n\U0001f600\n"
            self.assertEqual(list(iter_records(Reader(data.encode(), step))), data.splitlines())

    def test_frame(self):
        for data in (b"\n", b" \t\n", b"a\r\n", b"\xef\xbb\xbf{}\n"):
            self.denied(data, "FRAME")

    def test_truncated(self):
        self.denied(b"{}\nx", "MISSING_LF")

    def test_encoding(self):
        self.denied(b"secret\xff\n", "UTF8")

    def test_bad_read(self):
        for value in (None, "secret", bytearray(), b"x" * 2050):
            class Bad:
                def read(self, size):
                    return self.value

            bad = Bad()
            bad.value = value
            self.denied(bad, "READ")

    def test_reader_failure(self):
        class Broken:
            def read(self, size):
                raise RuntimeError("secret")

        self.denied(Broken(), "READ")

    def test_total(self):
        line = b"x" * 2047 + b"\n"
        data = line * 8192
        self.assertEqual((len(data), len(line)), (MAX_EVIDENCE_BYTES, MAX_RECORD_BYTES))
        for payload in (data[1:], data):
            self.assertEqual(sum(1 for _ in iter_records(Reader(payload))), 8192)
        reader = Reader(data + b"xmore\n")
        self.denied(reader, "BYTE_LIMIT")
        self.assertEqual(reader.pos, len(data) + 1)
        self.assertLess(reader.last, reader.pos)
        self.denied(b"\xff" + data, "BYTE_LIMIT")

    def test_tie(self):
        self.denied(Reader((b"x" * 2047 + b"\n") * 8191 + b"x" * 2049), "BYTE_LIMIT")

    def test_recovery(self):
        self.denied(b"x" * 2049, "RECORD_LIMIT")
        self.assertEqual(list(iter_records(b"{}\n")), ["{}"])
