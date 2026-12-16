"""Keep CodeBLEU 0.7.0's JavaScript data-flow order reproducible.

Both DFG_javascript and get_data_flow merge parent names with list(set(...)).
normalize_dataflow assigns numbers in that order. CPython 3.11 changed the
default string hash from SipHash-2-4 to SipHash-1-3, even for seed zero.

Use CPython 3.10's 64-bit, little-endian, seed-zero string hashes for the
symbols inside this one parser call. Do not change global hashing, the
installed CodeBLEU package, or its data-flow graph and scoring formulas.
"""

from functools import lru_cache
import sys

from codebleu import dataflow_match


_MASK = (1 << 64) - 1
_NATIVE = (sys.implementation.name == "cpython" and sys.hash_info.width == 64
           and sys.byteorder == "little" and sys.hash_info.algorithm == "siphash24"
           and not sys.flags.hash_randomization)


def _rotate(x, n):
    return ((x << n) | (x >> (64 - n))) & _MASK


def _rounds(a, b, c, d, count):
    for _ in range(count):
        a = (a + b) & _MASK
        c = (c + d) & _MASK
        b = _rotate(b, 13) ^ a
        d = _rotate(d, 16) ^ c
        a = _rotate(a, 32)
        a = (a + d) & _MASK
        c = (c + b) & _MASK
        d = _rotate(d, 21) ^ a
        b = _rotate(b, 17) ^ c
        c = _rotate(c, 32)
    return a, b, c, d


def _hash310(text):
    """SipHash-2-4 with a zero key over CPython's compact Unicode storage."""
    if not text:
        return 0
    if text.isascii():
        data = text.encode("ascii")
    else:
        largest = ord(max(text))
        encoding = ("latin-1" if largest < 256 else
                    "utf-16-le" if largest < 65536 else "utf-32-le")
        data = text.encode(encoding, errors="surrogatepass")
    a, b = 0x736f6d6570736575, 0x646f72616e646f6d
    c, d = 0x6c7967656e657261, 0x7465646279746573
    end = len(data) - len(data) % 8
    for pos in range(0, end, 8):
        block = int.from_bytes(data[pos:pos + 8], "little")
        a, b, c, d = _rounds(a, b, c, d ^ block, 2)
        a ^= block
    last = ((len(data) & 255) << 56) | int.from_bytes(data[end:], "little")
    a, b, c, d = _rounds(a, b, c, d ^ last, 2)
    a, b, c, d = _rounds(a ^ last, b, c ^ 0xff, d, 4)
    value = a ^ b ^ c ^ d
    if value >= 1 << 63:
        value -= 1 << 64
    return -2 if value == -1 else value


_short_hash = lru_cache(maxsize=16384)(_hash310)


class _Symbol(str):
    """Local to the DFG. All symbol keys in this graph use the same hash."""

    __slots__ = ("_value",)

    def __hash__(self):
        if not hasattr(self, "_value"):
            text = str(self)
            self._value = _short_hash(text) if len(text) <= 256 else _hash310(text)
        return self._value


def _javascript(node, index_to_code, states):
    symbols = {span: (index, _Symbol(name))
               for span, (index, name) in index_to_code.items()}
    return dataflow_match.dfg_function["javascript"](node, symbols, states)


def normalized_javascript(source, parser):
    extract = dataflow_match.dfg_function["javascript"] if _NATIVE else _javascript
    raw = dataflow_match.get_data_flow(source, [parser, extract])
    return dataflow_match.normalize_dataflow(raw)


def _standard_codebleu():
    """Use the same ordering in the legacy CodeBLEU diagnostic.

    CodeBLEU 0.7.0's high-level interface looks up a module-level registry.
    Bind a private registry to its two entry points so simultaneous evaluations
    and other users of the installed library do not affect one another.
    """
    from types import FunctionType, SimpleNamespace
    from codebleu import calc_codebleu

    if _NATIVE:
        return calc_codebleu

    def bind(function, **overrides):
        namespace = dict(function.__globals__, **overrides)
        return FunctionType(function.__code__, namespace, function.__name__,
                            function.__defaults__, function.__closure__)

    parsers = dict(dataflow_match.dfg_function, javascript=_javascript)
    match = bind(dataflow_match.corpus_dataflow_match, dfg_function=parsers)
    return bind(calc_codebleu, dataflow_match=SimpleNamespace(corpus_dataflow_match=match))


calc_codebleu = _standard_codebleu()
