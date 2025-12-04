from ast_nodes import Assignment, Contact, Node, Not, Parallel, Series
from lexer import Token,List, insert_implicit_series, tokenize


class ParseError(Exception):
    pass


class Parser:
    def __init__(self, tokens: List[Token]):
        self.tokens = tokens
        self.pos = 0

    @property
    def current(self) -> Token:
        return self.tokens[self.pos]

    def eat(self, expected_type: str) -> Token:
        tok = self.current
        if tok.type == expected_type:
            self.pos += 1
            return tok
        raise ParseError(f"Expected {expected_type}, found {tok.type} at position {tok.pos}")

    def match(self, expected_type: str) -> bool:
        if self.current.type == expected_type:
            self.pos += 1
            return True
        return False

    # --------- Top-level: ASSIGN statement ---------

    def parse_assignment(self) -> Assignment:
        """
        Parse: ASSIGN expression TO NAME SEMI
        """
        self.eat("ASSIGN")
        expr = self.parse_expression()
        self.eat("TO")

        out_tok = self.eat("NAME")
        output_name = out_tok.value

        # Some files might put multiple ASSIGNs on separate lines,
        # so we require a ';' at the end of each.
        if self.current.type == "SEMI":
            self.eat("SEMI")
        else:
            raise ParseError(f"Missing ';' after assignment to {output_name}")

        # Optionally ensure EOF or allow extra whitespace/comments
        # Here we'll allow extra tokens (like EOF) but you can tighten this.
        return Assignment(output=output_name, expr=expr)

    # --------- Expression grammar ---------

    def parse_expression(self) -> Node:
        """
        expression := term ( PLUS term )*
        """
        node = self.parse_term()
        branches = [node]

        while self.match("PLUS"):
            right = self.parse_term()
            branches.append(right)

        if len(branches) == 1:
            return branches[0]
        return Parallel(branches=branches)

    def parse_term(self) -> Node:
        """
        term := factor ( STAR factor )*
        """
        node = self.parse_factor()
        items = [node]

        while self.match("STAR"):
            right = self.parse_factor()
            items.append(right)

        if len(items) == 1:
            return items[0]
        return Series(items=items)

    def parse_factor(self) -> Node:
        """
        factor := TILDE factor
                | LPAREN expression RPAREN
                | NAME
        """
        tok = self.current

        # '~' factor (NOT)
        if tok.type == "TILDE":
            self.eat("TILDE")
            child = self.parse_factor()

            # If NOT is just on a NAME, treat it as back contact
            if isinstance(child, Contact) and not child.is_back:
                child.is_back = True
                return child

            # Otherwise keep as logical NOT node (if you want to support ~ on groups)
            return Not(child=child)

        # '(' expression ')'
        if tok.type == "LPAREN":
            self.eat("LPAREN")
            node = self.parse_expression()
            self.eat("RPAREN")
            return node

        # NAME → front contact by default
        if tok.type == "NAME":
            name_tok = self.eat("NAME")
            return Contact(name=name_tok.value, is_back=False)

        raise ParseError(f"Unexpected token {tok.type} ({tok.value}) at position {tok.pos}")


def parse_assign_line(line: str) -> Assignment:
    raw_tokens = tokenize(line)
    tokens = insert_implicit_series(raw_tokens)
    parser = Parser(tokens)
    assignment = parser.parse_assignment()
    return assignment


if __name__ == "__main__":
    # line = "ASSIGN (ALL_BLK.C1C3 + PC.C1C3 45GN_BLK.OPSI * ~45GN_UNBLK.OPSI) * CPS.STATUS TO 45GN_BLK;"
    # assign_ast = parse_assign_line(line)
    # print(assign_ast)
    cases = [
        "ASSIGN A * B TO X;",
        "ASSIGN A B TO X;",                   # implicit *
        "ASSIGN A + B * ~C TO Y;",
        "ASSIGN (A+B)*C TO Z;",
    ]
    for c in cases:
        print(c)
        print(parse_assign_line(c))
        print("-----")

