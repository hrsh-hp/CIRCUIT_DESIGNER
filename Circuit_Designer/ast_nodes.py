# AST node base
from dataclasses import dataclass
from lexer import Token,List

class Node: 
    pass

@dataclass
class Contact(Node):
    name: str
    is_back: bool = False  # True if ~ applied

@dataclass
class Series(Node):
    items: List[Node]      # series: A * B * C

@dataclass
class Parallel(Node):
    branches: List[Node]   # parallel: A + B + C

@dataclass
class Not(Node):
    child: Node            # only needed if you want ~() on a group

@dataclass
class Assignment(Node):
    output: str
    expr: Node
