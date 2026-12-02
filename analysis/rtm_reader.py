"""Read a ReportBuilder print form (.rtm) into a component tree.

KAcc's print forms are Delphi binary form files: the signature "TPF0", then one
component (class TppReport) with its properties and child components. Format:

    component := [flag byte 0xF?, [child position]] class-name name
                 property* 0x00  component* 0x00
    property  := name value          (names and class names are short strings:
                                      1 length byte + bytes)
    value     := type byte + payload, types as Delphi's TValueType (below)

Strings are TIS-620 (Thai) except UTF-8 / UTF-16 values, which say so in their
type byte. Binary values are kept as their size only.

Usage as a script prints the tree of one form (for exploring):
    python3 -I analysis/rtm_reader.py "<form.rtm>"
"""
from __future__ import annotations

import struct
import sys
from dataclasses import dataclass, field

# Delphi TValueType
NULL, LIST, INT8, INT16, INT32, EXTENDED, STRING, IDENT, FALSE, TRUE, BINARY, SET, LSTRING, \
    NIL, COLLECTION, SINGLE, CURRENCY, DATE, WSTRING, INT64, UTF8STRING, DOUBLE = range(22)


@dataclass
class Ident:
    """An identifier value, e.g. an enum like poPortrait."""
    name: str


@dataclass
class Binary:
    size: int


@dataclass
class Component:
    cls: str
    name: str
    props: dict = field(default_factory=dict)
    children: list["Component"] = field(default_factory=list)

    def walk(self):
        yield self
        for c in self.children:
            yield from c.walk()


class RtmError(ValueError):
    pass


def text(b: bytes) -> str:
    try:
        return b.decode("tis-620")
    except UnicodeDecodeError:
        return b.decode("cp874", errors="replace")


class Reader:
    def __init__(self, data: bytes, source: str = "?"):
        self.d, self.p, self.source = data, 0, source

    def fail(self, msg: str):
        raise RtmError(f"{self.source}: {msg} at byte {self.p}")

    def byte(self) -> int:
        if self.p >= len(self.d):
            self.fail("unexpected end of file")
        b = self.d[self.p]
        self.p += 1
        return b

    def take(self, n: int) -> bytes:
        if self.p + n > len(self.d):
            self.fail(f"value of {n} bytes runs past the end")
        b = self.d[self.p:self.p + n]
        self.p += n
        return b

    def short(self) -> str:
        return text(self.take(self.byte()))

    def peek(self) -> int:
        if self.p >= len(self.d):
            self.fail("unexpected end of file")
        return self.d[self.p]

    def value(self):
        t = self.byte()
        if t == NULL:
            return None
        if t == LIST:
            out = []
            while self.peek() != NULL:
                out.append(self.value())
            self.byte()
            return out
        if t == INT8:
            return struct.unpack("<b", self.take(1))[0]
        if t == INT16:
            return struct.unpack("<h", self.take(2))[0]
        if t == INT32:
            return struct.unpack("<i", self.take(4))[0]
        if t == INT64:
            return struct.unpack("<q", self.take(8))[0]
        if t == EXTENDED:
            return extended(self.take(10))
        if t == SINGLE:
            return struct.unpack("<f", self.take(4))[0]
        if t == DOUBLE:
            return struct.unpack("<d", self.take(8))[0]
        if t == CURRENCY:
            return struct.unpack("<q", self.take(8))[0] / 10000
        if t == DATE:
            return struct.unpack("<d", self.take(8))[0]
        if t == STRING:
            return text(self.take(self.byte()))
        if t == LSTRING:
            return text(self.take(struct.unpack("<I", self.take(4))[0]))
        if t == UTF8STRING:
            return self.take(struct.unpack("<I", self.take(4))[0]).decode("utf-8", errors="replace")
        if t == WSTRING:
            return self.take(2 * struct.unpack("<I", self.take(4))[0]).decode("utf-16-le", errors="replace")
        if t == IDENT:
            return Ident(self.short())
        if t == FALSE:
            return False
        if t == TRUE:
            return True
        if t == NIL:
            return Ident("nil")
        if t == BINARY:
            return Binary(len(self.take(struct.unpack("<I", self.take(4))[0])))
        if t == SET:
            out = set()
            while True:
                s = self.short()
                if not s:
                    return out
                out.add(s)
        if t == COLLECTION:
            items = []
            while self.peek() != NULL:
                if self.peek() in (INT8, INT16, INT32):
                    self.value()  # item order, not needed
                if self.byte() != LIST:
                    self.fail("collection item without list marker")
                items.append(self.properties())
            self.byte()
            return items
        self.fail(f"unknown value type {t}")

    def properties(self) -> dict:
        props = {}
        while self.peek() != NULL:
            name = self.short()
            start = self.p
            props[name] = self.value()
            if name == "ProgramStream" and isinstance(props[name], Binary):
                props[name] = program_stream(self.d[start + 5:self.p], self.source)
        self.byte()
        return props

    def component(self) -> Component:
        if self.peek() & 0xF0 == 0xF0:
            flags = self.byte() & 0x0F
            if flags & 2:  # ffChildPos
                self.value()
        c = Component(self.short(), self.short())
        c.props = self.properties()
        while self.peek() != NULL:
            c.children.append(self.component())
        self.byte()
        return c


def program_stream(data: bytes, source: str) -> list[dict]:
    """Older forms keep their RAP scripts in a binary ProgramStream: a list of
    (class name, properties) in the same format as the form itself."""
    r = Reader(data, source + " ProgramStream")
    out = []
    while r.p < len(data) and r.peek() != NULL:
        if r.byte() != LIST:  # each program starts with a list marker
            r.fail("ProgramStream item without list marker")
        cls = r.value()
        out.append({"class": cls, **r.properties()})
    return out


class TextFormError(RtmError):
    """The form is saved in Delphi's text format ("object ppReport1: TppReport")."""


def extended(b: bytes) -> float:
    """80-bit Intel extended float."""
    mant, se = struct.unpack("<QH", b)
    if se & 0x7FFF == 0 and mant == 0:
        return 0.0
    sign = -1.0 if se & 0x8000 else 1.0
    return sign * mant / (1 << 63) * 2.0 ** ((se & 0x7FFF) - 16383)


def read_form(path) -> Component:
    data = open(path, "rb").read()
    if not data:
        raise RtmError(f"{path}: empty file")
    if data.lstrip()[:7].lower() == b"object ":
        raise TextFormError(f"{path}: text-format form (not parsed)")
    if data[:4] != b"TPF0":
        raise RtmError(f"{path}: not a binary form file (no TPF0 signature)")
    r = Reader(data, str(path))
    r.p = 4
    root = r.component()
    return root


def dump(c: Component, depth: int = 0) -> None:
    pad = "  " * depth
    print(f"{pad}{c.cls} {c.name}")
    for k, v in c.props.items():
        s = repr(v)
        print(f"{pad}  .{k} = {s[:200]}")
    for ch in c.children:
        dump(ch, depth + 1)


if __name__ == "__main__":
    dump(read_form(sys.argv[1]))
