import tkinter as tk
from tkinter import Canvas, Scrollbar, filedialog, messagebox
from dataclasses import dataclass
from typing import List
from PIL import Image

# ======================================================
# 1. TOKENS & LEXER
# ======================================================

@dataclass
class Token:
    type: str    # 'NAME', 'PLUS', 'STAR', 'TILDE', 'LPAREN', ...
    value: str   # actual text
    pos: int     # index in original string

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

        # Operators / punctuation
        if ch in OPERATORS:
            tokens.append(Token(OPERATORS[ch], ch, i))
            i += 1
            continue

        # NAME / keyword: read until whitespace or operator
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
    # left side that can be in series
    return tok.type in ("NAME", "RPAREN")


def _is_series_rhs(tok: Token) -> bool:
    # right side that can be in series
    return tok.type in ("NAME", "LPAREN", "TILDE")


def insert_implicit_series(tokens: List[Token]) -> List[Token]:
    """
    Insert STAR tokens where series is implied:
    - between NAME/')' and NAME/'('/'~'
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
            # Insert synthetic STAR token
            new_tokens.append(Token("STAR", "*", cur_tok.pos))

    new_tokens.append(tokens[-1])
    return new_tokens


# ======================================================
# 2. AST NODES
# ======================================================

class Node:
    pass


@dataclass
class Contact(Node):
    name: str
    is_back: bool = False  # True if back contact (~)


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

    # current token
    @property
    def current(self) -> Token:
        return self.tokens[self.pos]

    # consume expected token
    def eat(self, expected_type: str) -> Token:
        tok = self.current
        if tok.type == expected_type:
            self.pos += 1
            return tok
        raise ParseError(f"Expected {expected_type}, found {tok.type} at position {tok.pos}")

    # optional match
    def match(self, expected_type: str) -> bool:
        if self.current.type == expected_type:
            self.pos += 1
            return True
        return False

    # ASSIGN expr TO NAME ;
    def parse_assignment(self) -> Assignment:
        self.eat("ASSIGN")
        expr = self.parse_expression()
        self.eat("TO")
        out_tok = self.eat("NAME")
        output_name = out_tok.value

        if self.current.type == "SEMI":
            self.eat("SEMI")
        else:
            raise ParseError(f"Missing ';' after assignment to {output_name}")

        return Assignment(output=output_name, expr=expr)

    # expression := term ( + term )*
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

    # factor := ~factor | (expression) | NAME
    def parse_factor(self) -> Node:
        tok = self.current

        if tok.type == "TILDE":
            self.eat("TILDE")
            child = self.parse_factor()

            # ~NAME → back contact directly
            if isinstance(child, Contact) and not child.is_back:
                child.is_back = True
                return child

            return Not(child=child)

        if tok.type == "LPAREN":
            self.eat("LPAREN")
            node = self.parse_expression()
            self.eat("RPAREN")
            return node

        if tok.type == "NAME":
            name_tok = self.eat("NAME")
            return Contact(name=name_tok.value, is_back=False)

        raise ParseError(f"Unexpected token {tok.type} ({tok.value}) at position {tok.pos}")


def parse_assign_line(line: str) -> Assignment:
    """
    Convenience helper: raw line → Assignment AST
    """
    raw_tokens = tokenize(line)
    tokens = insert_implicit_series(raw_tokens)
    parser = Parser(tokens)
    return parser.parse_assignment()


# ======================================================
# 3.5 DNF CONVERSION  (expression → parallel of series)
# ======================================================

def expr_to_dnf_terms(node: Node) -> List[List[Node]]:
    """
    Convert an expression node into Disjunctive Normal Form:
    - result is a list of terms
    - each term is a list of literal nodes in SERIES
    Overall expression = OR (PLUS) of these terms.
    """
    # Literal (contact / Not) → single term, single item
    if isinstance(node, Contact):
        return [[node]]

    if isinstance(node, Not):
        return [[node]]

    # Series: distribute
    if isinstance(node, Series):
        # start with one empty term
        terms: List[List[Node]] = [[]]

        for child in node.items:
            child_terms = expr_to_dnf_terms(child)
            new_terms: List[List[Node]] = []
            for base in terms:
                for ct in child_terms:
                    new_terms.append(base + ct)
            terms = new_terms

        return terms

    # Parallel: just union all branch terms
    if isinstance(node, Parallel):
        all_terms: List[List[Node]] = []
        for br in node.branches:
            all_terms.extend(expr_to_dnf_terms(br))
        return all_terms

    raise ValueError(f"Unsupported node type in DNF conversion: {type(node)}")


# ======================================================
# 4. DRAWING ENGINE (Tkinter)
# ======================================================

class LogicCircuitDrawerApp:
    """
    Tkinter app:
    - parses ASSIGN lines
    - converts expression to DNF (parallel of series terms)
    - draws rails + contact boxes + coil in a professional ladder style
    """

    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("Logic Circuit Drawer")

        # ---- layout constants ----
        self.canvas_width = 1600
        self.canvas_height = 800

        self.left_rail_x = 120            # X of left supply rail
        self.branch_start_offset = 40     # horizontal distance rail → first contact
        self.right_margin = 250           # space on right for coil
        self.branch_vertical_spacing = 70 # vertical spacing between parallel branches
        self.base_rung_spacing = 170      # vertical spacing between different ASSIGN rungs
        self.min_contact_width = 120      # minimum width for a contact box

        # ---- main frames ----
        main_frame = tk.Frame(root)
        main_frame.pack(fill="both", expand=True)

        # Input area
        input_frame = tk.Frame(main_frame)
        input_frame.pack(side="top", fill="x")

        tk.Label(
            input_frame,
            text="Enter ASSIGN statements (one per line):"
        ).pack(anchor="w", padx=5, pady=3)

        self.input_text = tk.Text(input_frame, height=6, width=180)
        self.input_text.pack(fill="x", padx=5)

        # Button bar
        btn_frame = tk.Frame(main_frame)
        btn_frame.pack(side="top", pady=5)

        tk.Button(btn_frame, text="Generate Circuit", command=self.on_generate).pack(side="left", padx=5)
        tk.Button(btn_frame, text="Clear Canvas", command=self.clear_canvas).pack(side="left", padx=5)
        tk.Button(btn_frame, text="Open .txt File", command=self.on_open_file).pack(side="left", padx=5)
        tk.Button(btn_frame, text="Save as JPG", command=lambda: self.save_as_image("jpg")).pack(side="left", padx=5)
        tk.Button(btn_frame, text="Save as PNG", command=lambda: self.save_as_image("png")).pack(side="left", padx=5)

        # Canvas area
        canvas_frame = tk.Frame(main_frame)
        canvas_frame.pack(fill="both", expand=True)

        self.canvas = Canvas(canvas_frame, width=self.canvas_width, height=self.canvas_height, bg="white")
        self.canvas.grid(row=0, column=0, sticky="nsew")

        self.v_scroll = Scrollbar(canvas_frame, orient="vertical", command=self.canvas.yview)
        self.v_scroll.grid(row=0, column=1, sticky="ns")

        self.h_scroll = Scrollbar(canvas_frame, orient="horizontal", command=self.canvas.xview)
        self.h_scroll.grid(row=1, column=0, sticky="ew")

        self.canvas.config(yscrollcommand=self.v_scroll.set, xscrollcommand=self.h_scroll.set)

        canvas_frame.rowconfigure(0, weight=1)
        canvas_frame.columnconfigure(0, weight=1)

        self.current_rung_y = 140
        self.header_drawn = False

    # -------------------------
    # high-level actions
    # -------------------------

    def clear_canvas(self):
        self.canvas.delete("all")
        self.current_rung_y = 140
        self.header_drawn = False
        self.update_scroll_region()

    def on_generate(self):
        self.clear_canvas()
        text = self.input_text.get("1.0", "end").strip()
        if not text:
            messagebox.showinfo("Info", "Please enter at least one ASSIGN statement.")
            return

        lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
        self.draw_from_lines(lines)

    def on_open_file(self):
        path = filedialog.askopenfilename(
            filetypes=[("Text files", "*.txt"), ("All files", "*.*")]
        )
        if not path:
            return

        try:
            with open(path, "r") as f:
                lines = [ln.strip() for ln in f.readlines() if ln.strip()]
        except Exception as e:
            messagebox.showerror("Error", f"Failed to read file:\n{e}")
            return

        self.clear_canvas()
        self.draw_from_lines(lines)

    def draw_from_lines(self, lines: List[str]):
        if not self.header_drawn:
            self.canvas.create_text(
                self.canvas_width // 2,
                40,
                text="Logic Circuit Diagram",
                font=("Arial", 14, "bold")
            )
            self.header_drawn = True

        for line in lines:
            try:
                assignment = parse_assign_line(line)
            except ParseError as pe:
                messagebox.showerror("Parse Error", f"Error in line:\n{line}\n\n{pe}")
                continue
            except Exception as e:
                messagebox.showerror("Error", f"Unexpected error in line:\n{line}\n\n{e}")
                continue

            self.draw_assignment(assignment)
            self.current_rung_y += self.base_rung_spacing

        self.update_scroll_region()

    # -------------------------
    # drawing helpers
    # -------------------------

    def draw_assignment(self, assignment: Assignment):
        """
        Draw one ladder rung in a professional style:
        - left & right rails
        - branches in parallel
        - contacts as boxes
        - coil on the right
        """
        center_y = self.current_rung_y

        # Convert expression to DNF → list of series terms
        terms = expr_to_dnf_terms(assignment.expr)
        branches = [Series(items=t) for t in terms]
        num_branches = len(branches)

        # Y coordinate for each branch, centered around center_y
        branch_ys = [
            center_y + (i - (num_branches - 1) / 2) * self.branch_vertical_spacing
            for i in range(num_branches)
        ]
        top_y = min(branch_ys)
        bottom_y = max(branch_ys)

        # We first draw branches (from branch_start_x) so we know max X used
        branch_start_x = self.left_rail_x + self.branch_start_offset
        branch_end_xs: List[int] = []

        for br, by in zip(branches, branch_ys):
            end_x = self.draw_series(branch_start_x, by, br)
            branch_end_xs.append(end_x)

        max_branch_end_x = max(branch_end_xs) if branch_end_xs else branch_start_x + 100

        # Decide where the right rail and coil will be
        right_rail_x = max_branch_end_x + 60
        coil_center_x = right_rail_x + 80

        # Draw left & right rails (vertical)
        rail_top = top_y - 40
        rail_bottom = bottom_y + 40

        self.canvas.create_line(
            self.left_rail_x, rail_top,
            self.left_rail_x, rail_bottom,
            width=2
        )
        self.canvas.create_line(
            right_rail_x, rail_top,
            right_rail_x, rail_bottom,
            width=2
        )

        # Draw branch junctions to rails
        for by, end_x in zip(branch_ys, branch_end_xs):
            # left: rail → branch start
            self._draw_junction(self.left_rail_x, by)
            self.canvas.create_line(
                self.left_rail_x, by,
                branch_start_x - 10, by,
                width=1
            )

            # right: branch end → rail
            self.canvas.create_line(
                end_x + 10, by,
                right_rail_x, by,
                width=1
            )
            self._draw_junction(right_rail_x, by)

        # Now connect center branch (or mid between) to coil
        coil_y = center_y
        self.canvas.create_line(
            right_rail_x, coil_y,
            coil_center_x - 30, coil_y,
            width=1
        )

        # Coil box
        coil_left = coil_center_x - 30
        coil_right = coil_center_x + 30
        coil_top = coil_y - 15
        coil_bottom = coil_y + 15

        self.canvas.create_rectangle(coil_left, coil_top, coil_right, coil_bottom, width=1)
        self.canvas.create_text(
            (coil_left + coil_right) / 2,
            coil_y,
            text=assignment.output,
            font=("Arial", 8, "bold")
        )

    def _draw_junction(self, x: int, y: int, radius: int = 3):
        """Draw a small filled dot at a rail/branch junction."""
        self.canvas.create_oval(
            x - radius, y - radius,
            x + radius, y + radius,
            fill="black", outline="black"
        )

    def draw_series(self, x: int, y: int, series: Series) -> int:
        cur_x = x
        for node in series.items:
            cur_x = self.draw_node(cur_x, y, node)
        return cur_x

    def draw_node(self, x: int, y: int, node: Node) -> int:
        if isinstance(node, Contact):
            return self.draw_contact_box(x, y, node)
        elif isinstance(node, Series):
            return self.draw_series(x, y, node)
        elif isinstance(node, Parallel):
            # nested parallel inside a branch (rare, but we support)
            return self.draw_nested_parallel(x, y, node)
        elif isinstance(node, Not):
            # Show as back contact with "~name" if ever kept
            name = getattr(node.child, "name", "?")
            return self.draw_contact_box(x, y, Contact(name=f"~{name}", is_back=True))
        return x

    def draw_nested_parallel(self, x: int, y: int, parallel: Parallel) -> int:
        """
        For a parallel block inside an already-parallel branch.
        We draw a small local fork.
        """
        branches = parallel.branches
        if not branches:
            return x

        num = len(branches)
        branch_ys = [
            y + (i - (num - 1) / 2) * (self.branch_vertical_spacing / 1.5)
            for i in range(num)
        ]
        end_xs: List[int] = []

        # left local fork
        for by in branch_ys:
            self.canvas.create_line(x, y, x, by, width=1)
            self._draw_junction(x, by)

        inner_start_x = x + 30

        for br, by in zip(branches, branch_ys):
            end_x = self.draw_series(inner_start_x, by, Series(items=[br]))
            end_xs.append(end_x)

        max_end_x = max(end_xs)

        # right local join
        for by, ex in zip(branch_ys, end_xs):
            self.canvas.create_line(ex, by, max_end_x, by, width=1)
            self.canvas.create_line(max_end_x, by, max_end_x, y, width=1)

        self.canvas.create_line(x, y, max_end_x, y, width=1)

        return max_end_x

    def draw_contact_box(self, x: int, y: int, contact: Contact) -> int:
        """
        Draw a single contact as a rectangular box on the rail.
        - rail enters from left, exits to right
        - label inside box
        - small "NO"/"NC" marker in corner
        """
        label = contact.name
        # heuristic width: base + per-char
        text_width = max(len(label), 6)
        box_width = max(self.min_contact_width, 12 + text_width * 6)

        start_x = x
        end_x = x + box_width

        # rail entering
        self.canvas.create_line(start_x, y, start_x + 10, y, width=1)

        # box
        box_left = start_x + 10
        box_right = end_x - 10
        box_top = y - 12
        box_bottom = y + 12

        self.canvas.create_rectangle(box_left, box_top, box_right, box_bottom, width=1)

        # label inside
        self.canvas.create_text(
            (box_left + box_right) / 2,
            y,
            text=label,
            font=("Arial", 7)
        )

        # NO/NC marker in bottom-left corner of box
        marker = "NC" if contact.is_back else "NO"
        self.canvas.create_text(
            box_left + 8,
            box_bottom - 5,
            text=marker,
            font=("Arial", 5)
        )

        # rail exiting
        self.canvas.create_line(end_x - 10, y, end_x, y, width=1)

        return end_x

    def update_scroll_region(self):
        self.canvas.config(scrollregion=self.canvas.bbox("all"))

    def save_as_image(self, format_type: str):
        """
        Save the current canvas content as JPG/PNG using PostScript + PIL.
        """
        file_path = filedialog.asksaveasfilename(
            defaultextension=f".{format_type}",
            filetypes=[(f"{format_type.upper()} files", f"*.{format_type}"),
                       ("All files", "*.*")]
        )
        if not file_path:
            return

        bbox = self.canvas.bbox("all")
        if not bbox:
            messagebox.showinfo("Info", "Nothing to save.")
            return

        x1, y1, x2, y2 = bbox
        width = x2 - x1 + 20
        height = y2 - y1 + 20

        ps_file = "temp_canvas.ps"
        self.canvas.postscript(
            file=ps_file,
            colormode="color",
            x=x1, y=y1,
            width=width, height=height
        )

        image = Image.open(ps_file)
        image = image.resize((width, height))
        image.save(file_path, format=format_type.upper())
        messagebox.showinfo("Saved", f"Circuit saved as {file_path}")


# ======================================================
# 5. MAIN
# ======================================================

if __name__ == "__main__":
    root = tk.Tk()
    app = LogicCircuitDrawerApp(root)
    root.mainloop()
