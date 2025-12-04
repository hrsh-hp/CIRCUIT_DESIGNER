// --------------- Token + Lexer -----------------

const OPERATORS = {
  "+": "PLUS",
  "*": "STAR",
  "~": "TILDE",
  "(": "LPAREN",
  ")": "RPAREN",
  ",": "COMMA",
  ";": "SEMI",
};

class Token {
  constructor(type, value, pos) {
    this.type = type;
    this.value = value;
    this.pos = pos;
  }
}

function tokenize(line) {
  const tokens = [];
  let i = 0;
  const n = line.length;

  while (i < n) {
    const ch = line[i];

    if (/\s/.test(ch)) {
      i++;
      continue;
    }

    if (OPERATORS[ch]) {
      tokens.push(new Token(OPERATORS[ch], ch, i));
      i++;
      continue;
    }

    const start = i;
    while (
      i < n &&
      !/\s/.test(line[i]) &&
      !Object.prototype.hasOwnProperty.call(OPERATORS, line[i])
    ) {
      i++;
    }
    const text = line.slice(start, i);
    const upper = text.toUpperCase();
    if (upper === "ASSIGN") {
      tokens.push(new Token("ASSIGN", text, start));
    } else if (upper === "TO") {
      tokens.push(new Token("TO", text, start));
    } else {
      tokens.push(new Token("NAME", text, start));
    }
  }

  tokens.push(new Token("EOF", "", n));
  return tokens;
}

function isSeriesLhs(tok) {
  return tok.type === "NAME" || tok.type === "RPAREN";
}

function isSeriesRhs(tok) {
  return (
    tok.type === "NAME" || tok.type === "LPAREN" || tok.type === "TILDE"
  );
}

function insertImplicitSeries(tokens) {
  if (!tokens.length) return tokens;
  const out = [];
  for (let i = 0; i < tokens.length - 1; i++) {
    const cur = tokens[i];
    const next = tokens[i + 1];
    out.push(cur);
    if (isSeriesLhs(cur) && isSeriesRhs(next)) {
      out.push(new Token("STAR", "*", cur.pos));
    }
  }
  out.push(tokens[tokens.length - 1]);
  return out;
}

// --------------- AST helpers -----------------

const Contact = (name, isBack = false) => ({ type: "Contact", name, isBack });
const Series = (items) => ({ type: "Series", items });
const Parallel = (branches) => ({ type: "Parallel", branches });
const Not = (child) => ({ type: "Not", child });
const Assignment = (output, expr) => ({ type: "Assignment", output, expr });

// --------------- Parser -----------------

class ParseError extends Error {}

class Parser {
  constructor(tokens) {
    this.tokens = tokens;
    this.pos = 0;
  }

  get current() {
    return this.tokens[this.pos];
  }

  eat(expected) {
    const tok = this.current;
    if (tok.type === expected) {
      this.pos++;
      return tok;
    }
    throw new ParseError(
      `Expected ${expected}, found ${tok.type} at position ${tok.pos}`
    );
  }

  match(expected) {
    if (this.current.type === expected) {
      this.pos++;
      return true;
    }
    return false;
  }

  parseAssignment() {
    this.eat("ASSIGN");
    const expr = this.parseExpression();
    this.eat("TO");
    const outTok = this.eat("NAME");
    const outputName = outTok.value;
    if (this.current.type === "SEMI") this.eat("SEMI");
    else throw new ParseError(`Missing ';' after assignment to ${outputName}`);
    return Assignment(outputName, expr);
  }

  // expression := term ( + term )*
  parseExpression() {
    let node = this.parseTerm();
    const branches = [node];

    while (this.match("PLUS")) {
      branches.push(this.parseTerm());
    }
    return branches.length === 1 ? branches[0] : Parallel(branches);
  }

  // term := factor ( * factor )*
  parseTerm() {
    let node = this.parseFactor();
    const items = [node];

    while (this.match("STAR")) {
      items.push(this.parseFactor());
    }
    return items.length === 1 ? items[0] : Series(items);
  }

  // factor := ~factor | (expression) | NAME
  parseFactor() {
    const tok = this.current;

    if (tok.type === "TILDE") {
      this.eat("TILDE");
      const child = this.parseFactor();
      if (child.type === "Contact" && !child.isBack) {
        child.isBack = true;
        return child;
      }
      return Not(child);
    }

    if (tok.type === "LPAREN") {
      this.eat("LPAREN");
      const node = this.parseExpression();
      this.eat("RPAREN");
      return node;
    }

    if (tok.type === "NAME") {
      const nameTok = this.eat("NAME");
      return Contact(nameTok.value, false);
    }

    throw new ParseError(
      `Unexpected token ${tok.type} (${tok.value}) at position ${tok.pos}`
    );
  }
}

function parseAssignLine(line) {
  const raw = tokenize(line);
  const toks = insertImplicitSeries(raw);
  const parser = new Parser(toks);
  return parser.parseAssignment();
}

// --------------- DNF conversion -----------------

function exprToDnfTerms(node) {
  // returns array of terms; each term = array of literal nodes
  if (node.type === "Contact" || node.type === "Not") {
    return [[node]];
  }

  if (node.type === "Series") {
    let terms = [[]]; // start with empty term
    for (const child of node.items) {
      const childTerms = exprToDnfTerms(child);
      const next = [];
      for (const base of terms) {
        for (const ct of childTerms) {
          next.push(base.concat(ct));
        }
      }
      terms = next;
    }
    return terms;
  }

  if (node.type === "Parallel") {
    let all = [];
    for (const br of node.branches) {
      all = all.concat(exprToDnfTerms(br));
    }
    return all;
  }

  throw new Error("Unsupported node in DNF: " + node.type);
}

// --------------- SVG drawing -----------------

const SVG_WIDTH = 1600;
const RUNG_START_Y = 120;
const RUNG_SPACING = 170;
const LEFT_RAIL_X = 120;
const BRANCH_OFFSET = 40;
const BRANCH_VERTICAL_SPACING = 70;
const MIN_CONTACT_WIDTH = 120;

function clearSvg(svg) {
  while (svg.firstChild) svg.removeChild(svg.firstChild);
}

function createSvgElement(svg, name, attrs) {
  const el = document.createElementNS("http://www.w3.org/2000/svg", name);
  for (const [k, v] of Object.entries(attrs)) el.setAttribute(k, v);
  svg.appendChild(el);
  return el;
}

function drawJunction(svg, x, y, r = 3) {
  createSvgElement(svg, "circle", {
    cx: x,
    cy: y,
    r,
    fill: "#e5e7eb",
  });
}

function drawContactBox(svg, x, y, contact) {
  const label = contact.name;
  const textWidth = Math.max(label.length, 6);
  const boxWidth = Math.max(MIN_CONTACT_WIDTH, 12 + textWidth * 6);

  const startX = x;
  const endX = x + boxWidth;

  // wire in
  createSvgElement(svg, "line", {
    x1: startX,
    y1: y,
    x2: startX + 10,
    y2: y,
    stroke: "#e5e7eb",
    "stroke-width": 1,
  });

  const boxLeft = startX + 10;
  const boxRight = endX - 10;
  const boxTop = y - 12;
  const boxBottom = y + 12;

  createSvgElement(svg, "rect", {
    x: boxLeft,
    y: boxTop,
    width: boxRight - boxLeft,
    height: boxBottom - boxTop,
    stroke: "#e5e7eb",
    "stroke-width": 1,
    fill: "none",
  });

  createSvgElement(svg, "text", {
    x: (boxLeft + boxRight) / 2,
    y: y + 3,
    "font-size": 9,
    "text-anchor": "middle",
  }).textContent = label;

  const marker = contact.isBack ? "NC" : "NO";
  createSvgElement(svg, "text", {
    x: boxLeft + 8,
    y: boxBottom - 3,
    "font-size": 6,
  }).textContent = marker;

  // wire out
  createSvgElement(svg, "line", {
    x1: endX - 10,
    y1: y,
    x2: endX,
    y2: y,
    stroke: "#e5e7eb",
    "stroke-width": 1,
  });

  return endX;
}

function drawNode(svg, x, y, node) {
  switch (node.type) {
    case "Contact":
      return drawContactBox(svg, x, y, node);
    case "Series":
      return drawSeries(svg, x, y, node);
    case "Parallel":
      return drawNestedParallel(svg, x, y, node);
    case "Not": {
      const name = node.child && node.child.name ? node.child.name : "?";
      return drawContactBox(svg, x, y, Contact("~" + name, true));
    }
    default:
      return x;
  }
}

function drawSeries(svg, x, y, series) {
  let curX = x;
  for (const item of series.items) {
    curX = drawNode(svg, curX, y, item);
  }
  return curX;
}

function drawNestedParallel(svg, x, y, parallel) {
  const branches = parallel.branches;
  if (!branches.length) return x;

  const num = branches.length;
  const ys = [];
  for (let i = 0; i < num; i++) {
    ys.push(y + (i - (num - 1) / 2) * (BRANCH_VERTICAL_SPACING / 1.5));
  }

  const endXs = [];

  for (const by of ys) {
    createSvgElement(svg, "line", {
      x1: x,
      y1: y,
      x2: x,
      y2: by,
      stroke: "#e5e7eb",
      "stroke-width": 1,
    });
    drawJunction(svg, x, by, 2.5);
  }

  const innerStartX = x + 30;

  branches.forEach((br, idx) => {
    const by = ys[idx];
    const endX = drawSeries(svg, innerStartX, by, Series([br]));
    endXs.push(endX);
  });

  const maxEndX = Math.max(...endXs);

  branches.forEach((br, idx) => {
    const by = ys[idx];
    const ex = endXs[idx];
    createSvgElement(svg, "line", {
      x1: ex,
      y1: by,
      x2: maxEndX,
      y2: by,
      stroke: "#e5e7eb",
      "stroke-width": 1,
    });
    createSvgElement(svg, "line", {
      x1: maxEndX,
      y1: by,
      x2: maxEndX,
      y2: y,
      stroke: "#e5e7eb",
      "stroke-width": 1,
    });
  });

  createSvgElement(svg, "line", {
    x1: x,
    y1: y,
    x2: maxEndX,
    y2: y,
    stroke: "#e5e7eb",
    "stroke-width": 1,
  });

  return maxEndX;
}

function drawAssignment(svg, assignment, rungIndex) {
  const centerY = RUNG_START_Y + rungIndex * RUNG_SPACING;

  const terms = exprToDnfTerms(assignment.expr);
  const branches = terms.map((t) => Series(t));
  const num = branches.length;

  const branchYs = [];
  for (let i = 0; i < num; i++) {
    branchYs.push(
      centerY + (i - (num - 1) / 2) * BRANCH_VERTICAL_SPACING
    );
  }

  const branchStartX = LEFT_RAIL_X + BRANCH_OFFSET;
  const endXs = [];

  // draw series for each branch
  branches.forEach((br, idx) => {
    const by = branchYs[idx];
    const endX = drawSeries(svg, branchStartX, by, br);
    endXs.push(endX);
  });

  const topY = Math.min(...branchYs);
  const bottomY = Math.max(...branchYs);
  const maxEndX = Math.max(...endXs, branchStartX + 120);

  const rightRailX = maxEndX + 60;
  const coilCenterX = rightRailX + 80;

  const railTop = topY - 40;
  const railBottom = bottomY + 40;

  // rails
  createSvgElement(svg, "line", {
    x1: LEFT_RAIL_X,
    y1: railTop,
    x2: LEFT_RAIL_X,
    y2: railBottom,
    stroke: "#e5e7eb",
    "stroke-width": 2,
  });
  createSvgElement(svg, "line", {
    x1: rightRailX,
    y1: railTop,
    x2: rightRailX,
    y2: railBottom,
    stroke: "#e5e7eb",
    "stroke-width": 2,
  });

  // branch connections
  branches.forEach((br, idx) => {
    const by = branchYs[idx];
    const ex = endXs[idx];

    // left
    drawJunction(svg, LEFT_RAIL_X, by, 3);
    createSvgElement(svg, "line", {
      x1: LEFT_RAIL_X,
      y1: by,
      x2: branchStartX - 10,
      y2: by,
      stroke: "#e5e7eb",
      "stroke-width": 1,
    });

    // right
    createSvgElement(svg, "line", {
      x1: ex + 10,
      y1: by,
      x2: rightRailX,
      y2: by,
      stroke: "#e5e7eb",
      "stroke-width": 1,
    });
    drawJunction(svg, rightRailX, by, 3);
  });

  // coil
  const coilY = centerY;
  createSvgElement(svg, "line", {
    x1: rightRailX,
    y1: coilY,
    x2: coilCenterX - 30,
    y2: coilY,
    stroke: "#e5e7eb",
    "stroke-width": 1,
  });

  const coilLeft = coilCenterX - 30;
  const coilRight = coilCenterX + 30;
  const coilTop = coilY - 15;
  const coilBottom = coilY + 15;

  createSvgElement(svg, "rect", {
    x: coilLeft,
    y: coilTop,
    width: coilRight - coilLeft,
    height: coilBottom - coilTop,
    stroke: "#e5e7eb",
    "stroke-width": 1,
    fill: "none",
  });

  createSvgElement(svg, "text", {
    x: (coilLeft + coilRight) / 2,
    y: coilY + 3,
    "font-size": 10,
    "text-anchor": "middle",
  }).textContent = assignment.output;
}

// --------------- Wiring UI -----------------

const svg = document.getElementById("diagram");
const inputEl = document.getElementById("logicInput");
const renderBtn = document.getElementById("renderBtn");
const clearBtn = document.getElementById("clearBtn");

renderBtn.addEventListener("click", () => {
  const raw = inputEl.value.trim();
  if (!raw) return;

  const lines = raw
    .split(/\r?\n/)
    .map((l) => l.trim())
    .filter((l) => l.length > 0);

  const assignments = [];
  try {
    for (const line of lines) {
      assignments.push(parseAssignLine(line));
    }
  } catch (err) {
    console.error(err);
    alert("Parse error: " + err.message);
    return;
  }

  clearSvg(svg);

  const height =
    RUNG_START_Y +
    (assignments.length - 1) * RUNG_SPACING +
    120;
  svg.setAttribute("width", SVG_WIDTH);
  svg.setAttribute("height", height);
  svg.setAttribute("viewBox", `0 0 ${SVG_WIDTH} ${height}`);

  assignments.forEach((ass, i) => drawAssignment(svg, ass, i));
});

clearBtn.addEventListener("click", () => {
  inputEl.value = "";
  clearSvg(svg);
});
