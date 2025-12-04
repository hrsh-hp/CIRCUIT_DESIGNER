from dataclasses import dataclass
from typing import List, Optional

# ---------- Token definition ----------

@dataclass
class Token:
    type: str    # e.g. 'NAME', 'PLUS', 'STAR', ...
    value: str   # original text (for NAME) or symbol itself
    pos: int     # index in the original string (useful for errors)

    def __repr__(self):
        return f"Token({self.type}, {self.value!r})"


# ---------- Lexer ----------

OPERATORS = {
    '+': 'PLUS',
    '*': 'STAR',
    '~': 'TILDE',
    '(': 'LPAREN',
    ')': 'RPAREN',
    ',': 'COMMA',
    ';': 'SEMI',
}

def tokenize(line: str) -> List[Token]:
    """
    Convert a raw ASSIGN line into a list of tokens.
    Does NOT insert implicit '*' yet.
    """
    tokens: List[Token] = []
    i = 0
    n = len(line)

    while i < n:
        ch = line[i]

        # Skip whitespace
        if ch.isspace():
            i += 1
            continue

        # Operator / punctuation
        if ch in OPERATORS:
            tokens.append(Token(OPERATORS[ch], ch, i))
            i += 1
            continue

        # Letters, digits, dots, underscores, etc → NAME or keyword
        # We treat everything up to whitespace or operator as one NAME-ish token
        start = i
        while i < n and not line[i].isspace() and line[i] not in OPERATORS:
            i += 1
        text = line[start:i]

        # Normalize keywords ASSIGN / TO (case-insensitive)
        upper = text.upper()
        if upper == "ASSIGN":
            tokens.append(Token("ASSIGN", text, start))
        elif upper == "TO":
            tokens.append(Token("TO", text, start))
        else:
            tokens.append(Token("NAME", text, start))

    tokens.append(Token("EOF", "", n))
    return tokens


# ---------- Implicit series (*) insertion ----------

def _is_series_lhs(tok: Token) -> bool:
    """
    Token on the left side that can be part of implicit series.
    e.g. NAME, ')' 
    """
    return tok.type in ("NAME", "RPAREN")


def _is_series_rhs(tok: Token) -> bool:
    """
    Token on the right side that can be part of implicit series.
    e.g. NAME, '(', '~'
    """
    return tok.type in ("NAME", "LPAREN", "TILDE")


def insert_implicit_series(tokens: List[Token]) -> List[Token]:
    """
    Insert STAR tokens where series is implied:
    - between NAME/')' and NAME/'('/'~'
    - but not across operators like +, *, ASSIGN, TO, COMMA, SEMI
    """
    if not tokens:
        return tokens

    new_tokens: List[Token] = []
    n = len(tokens)

    for i in range(n - 1):
        cur_tok = tokens[i]
        next_tok = tokens[i + 1]

        new_tokens.append(cur_tok)

        if _is_series_lhs(cur_tok) and _is_series_rhs(next_tok):
            # Insert synthetic STAR token for implicit series
            # pos: reuse cur_tok.pos for simplicity
            star_tok = Token("STAR", "*", cur_tok.pos)
            new_tokens.append(star_tok)

    # Add last token
    new_tokens.append(tokens[-1])
    return new_tokens

if __name__ == "__main__":
    line = "ASSIGN (ALL_BLK.C1C3 + PC.C1C3 45GN_BLK.OPSI * ~45GN_UNBLK.OPSI) TO 45GN_BLK;"
    toks = tokenize(line)
    toks2 = insert_implicit_series(toks)
    for t in toks2:
        print(t)
