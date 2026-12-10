#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
js_strings.py — estrazione e sostituzione sicura di stringhe in codice
JavaScript (inline nei <script> delle pagine o in file .js).

Serve a mulan per tradurre i testi "vivi" generati dal JavaScript:
quesiti dei quiz, banner di esito, messaggi di stato, ecc.

Principi di sicurezza:
  - mini-lexer che riconosce commenti (// e /* */), regex letterali,
    stringhe '...' "..." e template literal `...` con annidamento ${...};
  - i ${...} dei template NON vengono mai toccati: si traducono solo i
    "chunk" di testo puro tra un'espressione e l'altra, quindi il codice
    generato resta sintatticamente identico;
  - le stringhe con escape non gestiti non vengono estratte (prudenza:
    meglio non tradurre che rompere il codice);
  - alla riscrittura si ri-escapano backslash, apici/quote e caratteri
    di controllo nella stessa notazione del quote originale.

API:
  harvest_strings(code)        -> [testi traducibili]  (fase tag/scan)
  replace_strings(code, map)   -> (code_nuovo, n_sostituzioni)  (fase build)
"""
import re

# parole chiave dopo cui una '/' e' sicuramente una regex e non una divisione
_REGEX_KEYWORDS = {
    'return', 'typeof', 'instanceof', 'in', 'of', 'new', 'delete', 'void',
    'throw', 'case', 'do', 'else', 'yield', 'await',
}
_REGEX_PREV_CHARS = set('(,=:[!&|?{};+-*%~^<>\n')

_SIMPLE_ESCAPES = {
    'n': '\n', 't': '\t', 'r': '\r', 'b': '\b', 'f': '\f', 'v': '\v',
    '0': '\0', '\\': '\\', "'": "'", '"': '"', '`': '`', '$': '$',
    '\n': '',  # line continuation
}


def _decode_js(raw):
    """Decodifica gli escape di una stringa JS. Ritorna None se contiene
    escape non gestiti: in quel caso la stringa non si tocca."""
    out = []
    i, n = 0, len(raw)
    while i < n:
        ch = raw[i]
        if ch != '\\':
            out.append(ch)
            i += 1
            continue
        if i + 1 >= n:
            return None
        e = raw[i + 1]
        if e == 'x':
            m = re.match(r'[0-9a-fA-F]{2}', raw[i + 2:i + 4])
            if not m:
                return None
            out.append(chr(int(m.group(0), 16)))
            i += 4
        elif e == 'u':
            if raw[i + 2:i + 3] == '{':
                j = raw.find('}', i + 3)
                if j < 0 or j - i > 8:
                    return None
                try:
                    out.append(chr(int(raw[i + 3:j], 16)))
                except ValueError:
                    return None
                i = j + 1
            else:
                m = re.match(r'[0-9a-fA-F]{4}', raw[i + 2:i + 6])
                if not m:
                    return None
                out.append(chr(int(m.group(0), 16)))
                i += 6
        elif e in _SIMPLE_ESCAPES:
            out.append(_SIMPLE_ESCAPES[e])
            i += 2
        else:
            return None
    return ''.join(out)


def _encode_js(text, quote):
    """Ri-escapa un testo per la riscrittura nel quote originale."""
    out = []
    for ch in text:
        if ch == '\\':
            out.append('\\\\')
        elif ch == quote:
            out.append('\\' + quote)
        elif ch == '\n':
            out.append('\\n')
        elif ch == '\r':
            out.append('\\r')
        elif ch == '\t':
            out.append('\\t')
        elif quote == '`' and ch == '`':
            out.append('\\`')
        else:
            out.append(ch)
    s = ''.join(out)
    if quote == '`':
        s = s.replace('${', '\\${')
    return s


class _Literal(object):
    __slots__ = ('quote', 'start', 'end', 'text_parts')

    def __init__(self, quote, start, end, text_parts):
        self.quote = quote            # ' " `
        self.start = start            # offset apertura
        self.end = end                # offset oltre la chiusura
        self.text_parts = text_parts  # [(start, end)] del SOLO testo (chunk)


def _regex_allowed(code, i):
    """True se la '/' alla posizione i apre una regex letterale."""
    j = i - 1
    while j >= 0 and code[j] in ' \t\r\n':
        j -= 1
    if j < 0:
        return True
    prev = code[j]
    if prev in _REGEX_PREV_CHARS:
        return True
    # parola chiave subito prima ('return /re/', 'case /re/')
    k = j
    while k >= 0 and (code[k].isalnum() or code[k] in '_$'):
        k -= 1
    word = code[k + 1:j + 1]
    return word in _REGEX_KEYWORDS


def _skip_regex(code, i):
    """Salta una regex letterale che inizia alla posizione i ('/')."""
    j = i + 1
    in_class = False
    n = len(code)
    while j < n:
        ch = code[j]
        if ch == '\\':
            j += 2
            continue
        if ch == '[':
            in_class = True
        elif ch == ']':
            in_class = False
        elif ch == '/' and not in_class:
            j += 1
            while j < n and code[j].isalpha():  # flag g,i,m,s,u,y
                j += 1
            return j
        elif ch == '\n':
            return j  # non era una regex: ci si ferma e si riparte
        j += 1
    return n


def _parse_literal(code, i):
    """Parse di una stringa che inizia a i (quote in code[i]).
    Ritorna (_Literal, next_index); _Literal e' None se non chiude."""
    n = len(code)
    quote = code[i]
    j = i + 1
    text_parts = []
    buf_start = j
    while j < n:
        ch = code[j]
        if ch == '\\':
            j += 2
            continue
        if quote == '`' and ch == '$' and j + 1 < n and code[j + 1] == '{':
            if j > buf_start:
                text_parts.append((buf_start, j))
            # salta l'espressione ${...} (con stringhe annidate)
            depth = 1
            j += 2
            while j < n and depth:
                c2 = code[j]
                if c2 in ('\'', '"', '`'):
                    _, j2 = _parse_literal(code, j)
                    j = j2 if j2 > j else j + 1
                    continue
                if c2 == '/' and _regex_allowed(code, j):
                    j = _skip_regex(code, j)
                    continue
                if c2 == '{':
                    depth += 1
                elif c2 == '}':
                    depth -= 1
                j += 1
            buf_start = j
            continue
        if ch == quote:
            if j > buf_start:
                text_parts.append((buf_start, j))
            return _Literal(quote, i, j + 1, text_parts), j + 1
        j += 1
    # stringa non chiusa (codice rotto): non toccare nulla
    return None, i + 1


def iter_literals(code):
    """Tutte le stringhe letterali del codice, commenti e regex esclusi."""
    lits = []
    i, n = 0, len(code)
    while i < n:
        c = code[i]
        if c == '/' and i + 1 < n and code[i + 1] == '/':
            j = code.find('\n', i)
            i = n if j < 0 else j + 1
            continue
        if c == '/' and i + 1 < n and code[i + 1] == '*':
            j = code.find('*/', i + 2)
            i = n if j < 0 else j + 2
            continue
        if c == '/' and _regex_allowed(code, i):
            i = _skip_regex(code, i)
            continue
        if c in ('\'', '"', '`'):
            lit, i2 = _parse_literal(code, i)
            if lit:
                lits.append(lit)
            i = i2
            continue
        i += 1
    return lits


_TAG_RE = re.compile(r'<[^>]+>')
_CODEISH_RE = re.compile(r'[=;{}$\\]|\bfunction\b|\bvar\b|\blet\b|\bconst\b'
                         r'|\breturn\b|=>|\bdocument\b|\bwindow\b')
_PATH_RE = re.compile(r'^[\w./#?=&%:-]+\.(php|json|html?|css|js|mjs|png|jpe?g'
                      r'|svg|gif|webp|mp3|mp4|pdf|woff2?|txt|xml)([?#].*)?$',
                      re.I)


def is_translatable(text):
    """Euristica: True se la stringa e' testo utente e non codice/path."""
    s = (text or '').strip()
    if len(s) < 3 or len(s) > 500:
        return False
    if _PATH_RE.match(s):
        return False
    if re.match(r'^(?:https?:)?//', s) or re.match(r'^(?:mailto|tel|ftp):', s):
        return False
    # tolgo eventuale markup: il testo visibile e' quello che conta
    stripped = _TAG_RE.sub(' ', s)
    if not re.search(r'[A-Za-z\u00c0-\u024f]{2}', stripped):
        return False          # nessuna parola: id/numero/simboli
    if _CODEISH_RE.search(stripped):
        return False          # assomiglia a codice
    if not re.search(r'\s', stripped):
        # token unico senza spazi: solo parole naturali tipo 'Submit',
        # 'Ready' ('content-type', 'snake_case', 'POST' restano esclusi)
        if not re.match(r'^[A-Z][a-z]{2,}$', s):
            return False
    return True


def harvest_strings(code):
    """Testi traducibili presenti nel codice (chunk di template inclusi)."""
    out = []
    seen = set()
    for lit in iter_literals(code or ''):
        for start, end in lit.text_parts:
            dec = _decode_js(code[start:end])
            if dec is None:
                continue
            s = dec.strip()
            if not s or s in seen or not is_translatable(s):
                continue
            seen.add(s)
            out.append(s)
    return out


def replace_strings(code, mapping):
    """Sostituisce i testi presenti in mapping (testo -> traduzione).
    I ${...} dei template restano intatti. Ritorna (code, n)."""
    if not mapping or not code:
        return code, 0
    repl = []
    n = 0
    for lit in iter_literals(code):
        for start, end in lit.text_parts:
            dec = _decode_js(code[start:end])
            if dec is None:
                continue
            key = dec.strip()
            tr = mapping.get(dec)
            if tr is None:
                tr = mapping.get(key)
                if tr is not None and tr != dec:
                    # match sulla versione 'stripped': ripristino il
                    # padding (spazi iniziali/finali) del chunk originale
                    lead = dec[:len(dec) - len(dec.lstrip())]
                    trail = dec[len(dec.rstrip()):]
                    tr = lead + tr.strip() + trail
            if not tr or tr == dec:
                continue
            repl.append((start, end, _encode_js(tr, lit.quote)))
            n += 1
    for start, end, new in sorted(repl, key=lambda t: t[0], reverse=True):
        code = code[:start] + new + code[end:]
    return code, n
