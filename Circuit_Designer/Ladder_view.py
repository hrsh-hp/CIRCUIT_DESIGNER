import tkinter as tk
from tkinter import Canvas, Scrollbar, messagebox
from dataclasses import dataclass
from typing import List

# ======================================================
# 1. TOKENIZER
# ======================================================

@dataclass
class Token:
    type: str    # 'NAME', 'PLUS', 'STAR', ...
    value: str
    pos: int

    def __repr__(self):
        return f"Token({self.type}, {self.value!r})"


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
    tokens: List[Token] = []
    i = 0
    n = len(line)

    while i < n:
        ch = line[i]
        if ch.isspace():
            i += 1
            continue

        if ch in OPERATORS:
            tokens.append(Token(OPERATORS[ch], ch, i))
            i += 1
            continue

        start = i
        while i < n and (not line[i].isspace()) and (line[i] not in OPERATORS):
            i += 1
        text = line[start:i]

        upper = text.upper()
        if upper == "ASSIGN":
            tokens.append(Token("ASSIGN", text, start))
        elif upper == "TO":
            tokens.append(Token("TO", text, start))
        else:
            tokens.append(Token("NAME", text, start))

    tokens.append(Token("EOF", "", n))
    return tokens


def _is_series_lhs(tok: Token) -> bool:
    return tok.type in ("NAME", "RPAREN")


def _is_series_rhs(tok: Token) -> bool:
    return tok.type in ("NAME", "LPAREN", "TILDE")


def insert_implicit_series(tokens: List[Token]) -> List[Token]:
    if not tokens:
        return tokens
    out: List[Token] = []
    for i in range(len(tokens) - 1):
        cur = tokens[i]
        nxt = tokens[i + 1]
        out.append(cur)
        if _is_series_lhs(cur) and _is_series_rhs(nxt):
            out.append(Token("STAR", "*", cur.pos))
    out.append(tokens[-1])
    return out


# ======================================================
# 2. AST NODES
# ======================================================

class Node:
    pass


@dataclass
class Contact(Node):
    name: str
    is_back: bool = False  # normally closed if True


@dataclass
class Series(Node):
    items: List[Node]


@dataclass
class Parallel(Node):
    branches: List[Node]


@dataclass
class Not(Node):
    child: Node


@dataclass
class Assignment(Node):
    output: str
    expr: Node


# ======================================================
# 3. PARSER
# ======================================================

class ParseError(Exception):
    pass


class Parser:
    def __init__(self, tokens: List[Token]):
        self.tokens = tokens
        self.pos = 0

    @property
    def current(self) -> Token:
        return self.tokens[self.pos]

    def eat(self, expected: str) -> Token:
        tok = self.current
        if tok.type == expected:
            self.pos += 1
            return tok
        raise ParseError(f"Expected {expected}, found {tok.type} at pos {tok.pos}")

    def match(self, expected: str) -> bool:
        if self.current.type == expected:
            self.pos += 1
            return True
        return False

    def parse_assignment(self) -> Assignment:
        self.eat("ASSIGN")
        expr = self.parse_expression()
        self.eat("TO")
        out_tok = self.eat("NAME")
        if self.current.type == "SEMI":
            self.eat("SEMI")
        else:
            raise ParseError(f"Missing ';' after {out_tok.value}")
        return Assignment(output=out_tok.value, expr=expr)

    # expr := term ( + term )*
    def parse_expression(self) -> Node:
        node = self.parse_term()
        branches = [node]
        while self.match("PLUS"):
            branches.append(self.parse_term())
        if len(branches) == 1:
            return branches[0]
        return Parallel(branches=branches)

    # term := factor ( * factor )*
    def parse_term(self) -> Node:
        node = self.parse_factor()
        items = [node]
        while self.match("STAR"):
            items.append(self.parse_factor())
        if len(items) == 1:
            return items[0]
        return Series(items=items)

    # factor := ~factor | (expr) | NAME
    def parse_factor(self) -> Node:
        tok = self.current
        if tok.type == "TILDE":
            self.eat("TILDE")
            child = self.parse_factor()
            if isinstance(child, Contact) and not child.is_back:
                child.is_back = True
                return child
        # treat ~(...) as Not node if it ever appears
            return Not(child=child)

        if tok.type == "LPAREN":
            self.eat("LPAREN")
            node = self.parse_expression()
            self.eat("RPAREN")
            return node

        if tok.type == "NAME":
            t = self.eat("NAME")
            return Contact(name=t.value)

        raise ParseError(f"Unexpected token {tok.type} at {tok.pos}")


def parse_assign_line(line: str) -> Assignment:
    raw = tokenize(line)
    tokens = insert_implicit_series(raw)
    parser = Parser(tokens)
    return parser.parse_assignment()


# ======================================================
# 4. LADDER VIEW (AST-BASED DRAWING)
# ======================================================

class LadderViewApp:
    """
    Draws proper ladder rungs following the AST structure:
    - Series → contacts/blocks in a row
    - Parallel → branches, then series continues after join
    """

    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("Ladder View")

        # layout constants
        self.canvas_width = 1600
        self.canvas_height = 900
        self.left_margin = 80
        self.rung_start_y = 120
        self.rung_gap = 160
        self.branch_gap = 60
        self.contact_min_width = 90

        main = tk.Frame(root)
        main.pack(fill="both", expand=True)

        # input
        top = tk.Frame(main)
        top.pack(side="top", fill="x")

        tk.Label(top, text="ASSIGN statements:").pack(anchor="w", padx=6, pady=4)

        self.input_text = tk.Text(top, height=5, width=160)
        self.input_text.pack(fill="x", padx=6)

        btn_bar = tk.Frame(top)
        btn_bar.pack(anchor="w", pady=4, padx=6)
        tk.Button(btn_bar, text="Update Display",
                  command=self.update_display).pack(side="left", padx=2)
        tk.Button(btn_bar, text="Clear",
                  command=self.clear_canvas).pack(side="left", padx=2)

        # canvas
        mid = tk.Frame(main)
        mid.pack(fill="both", expand=True)

        self.canvas = Canvas(mid, width=self.canvas_width, height=self.canvas_height, bg="white")
        self.canvas.grid(row=0, column=0, sticky="nsew")

        self.v_scroll = Scrollbar(mid, orient="vertical", command=self.canvas.yview)
        self.v_scroll.grid(row=0, column=1, sticky="ns")

        self.h_scroll = Scrollbar(mid, orient="horizontal", command=self.canvas.xview)
        self.h_scroll.grid(row=1, column=0, sticky="ew")

        self.canvas.configure(yscrollcommand=self.v_scroll.set, xscrollcommand=self.h_scroll.set)
        mid.rowconfigure(0, weight=1)
        mid.columnconfigure(0, weight=1)

        self.current_rung_y = self.rung_start_y

    # ---------- high-level actions ----------

    def clear_canvas(self):
        self.canvas.delete("all")
        self.current_rung_y = self.rung_start_y
        self.update_scroll_region()

    def update_display(self):
        self.clear_canvas()
        text = self.input_text.get("1.0", "end").strip()
        if not text:
            return

        lines = [ln.strip() for ln in text.splitlines() if ln.strip()]

        for line in lines:
            try:
                assignment = parse_assign_line(line)
            except ParseError as e:
                messagebox.showerror("Parse error", f"Line:\n{line}\n\n{e}")
                continue

            self.draw_assignment(assignment)
            self.current_rung_y += self.rung_gap

        self.update_scroll_region()

    # ---------- core drawing ----------

    def draw_assignment(self, assignment: Assignment):
        y = self.current_rung_y
        left_x = self.left_margin
        start_x = left_x + 40  # point where first element begins

        # draw left wire from margin to first element
        self.canvas.create_line(left_x, y, start_x - 10, y, width=1)

        # draw expression as series/parallel network
        end_x = self.draw_node(start_x, y, assignment.expr)

        # coil on right
        coil_x = end_x + 60
        self.draw_coil(end_x, coil_x, y, assignment.output)

        # label above coil
        self.canvas.create_text(coil_x, y - 16, text=assignment.output,
                                font=("Arial", 8))

    def draw_node(self, x: int, y: int, node: Node) -> int:
        if isinstance(node, Contact):
            return self.draw_contact(x, y, node)
        if isinstance(node, Series):
            return self.draw_series(x, y, node)
        if isinstance(node, Parallel):
            return self.draw_parallel(x, y, node)
        if isinstance(node, Not):
            name = getattr(node.child, "name", "?")
            return self.draw_contact(x, y, Contact(name=f"~{name}", is_back=True))
        return x

    def draw_series(self, x: int, y: int, series: Series) -> int:
        cur_x = x
        for item in series.items:
            cur_x = self.draw_node(cur_x, y, item)
        return cur_x

    def draw_parallel(self, x: int, y: int, parallel: Parallel) -> int:
        """
        Draw a parallel block in the middle of a series:
        - wire arrives at x,y
        - branches go down/up from that point
        - branches rejoin at x_out
        """
        branches = parallel.branches
        if not branches:
            return x

        n = len(branches)
        branch_ys = [
            y + (i - (n - 1) / 2) * self.branch_gap
            for i in range(n)
        ]
        branch_start_x = x + 30
        end_xs: List[int] = []

        # vertical wires from main rung to branches
        for by in branch_ys:
            self.canvas.create_line(x, y, x, by, width=1)
            self.canvas.create_oval(x - 2, by - 2, x + 2, by + 2, fill="black")

        # draw each branch
        for br, by in zip(branches, branch_ys):
            end_x = self.draw_node(branch_start_x, by, br)
            end_xs.append(end_x)

        max_end_x = max(end_xs)

        # join branches back to main rung
        for by, ex in zip(branch_ys, end_xs):
            self.canvas.create_line(ex + 10, by, max_end_x, by, width=1)
            self.canvas.create_line(max_end_x, by, max_end_x, y, width=1)
            self.canvas.create_oval(max_end_x - 2, by - 2, max_end_x + 2, by + 2, fill="black")

        # main horizontal wire through parallel block
        self.canvas.create_line(x, y, max_end_x, y, width=1)

        return max_end_x

    def draw_contact(self, x: int, y: int, contact: Contact) -> int:
        """
        Classic ladder contact:
        - two vertical bars on the rung
        - NC has diagonal slash
        - label above
        """
        label = contact.name
        text_len = max(len(label), 4)
        symbol_width = max(self.contact_min_width, 20 + text_len * 7)

        start_x = x
        end_x = x + symbol_width

        # wire in
        self.canvas.create_line(start_x, y, start_x + 10, y, width=1)

        bar_left_x = start_x + 20
        bar_right_x = end_x - 20
        bar_top = y - 10
        bar_bottom = y + 10

        # bars
        self.canvas.create_line(bar_left_x, bar_top, bar_left_x, bar_bottom, width=1)
        self.canvas.create_line(bar_right_x, bar_top, bar_right_x, bar_bottom, width=1)

        # NC slash
        if contact.is_back:
            self.canvas.create_line(bar_left_x, bar_top, bar_right_x, bar_bottom, width=1)

        # wire out
        self.canvas.create_line(end_x - 10, y, end_x, y, width=1)

        # label
        self.canvas.create_text((bar_left_x + bar_right_x) / 2, y - 14,
                                text=label, font=("Arial", 7))

        return end_x

    def draw_coil(self, from_x: int, to_x: int, y: int, label: str):
        """
        Ladder coil: () symbol.
        """
        # wire up to coil
        self.canvas.create_line(from_x, y, to_x - 25, y, width=1)

        coil_left = to_x - 25
        coil_right = to_x + 25
        coil_top = y - 12
        coil_bottom = y + 12

        # two arcs
        self.canvas.create_arc(coil_left, coil_top, coil_right, coil_bottom,
                               start=60, extent=240, style="arc", width=1)
        self.canvas.create_arc(coil_left, coil_top, coil_right, coil_bottom,
                               start=-60, extent=240, style="arc", width=1)

    def update_scroll_region(self):
        self.canvas.config(scrollregion=self.canvas.bbox("all"))


# ======================================================
# 5. MAIN
# ======================================================

if __name__ == "__main__":
    root = tk.Tk()
    app = LadderViewApp(root)
    root.mainloop()
