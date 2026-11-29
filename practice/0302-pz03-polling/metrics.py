"""Compare two PollingEngine methods using the counting rule in protocol.md."""

import ast
import io
import keyword
import math
import tokenize
from collections import Counter
from pathlib import Path


SOURCE = Path(__file__).resolve().parents[2] / "src/da/polling_engine.py"
METHODS = ("__init__", "_mark_all_tags_bad")


def measure(source, method):
    body = method.body
    if isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant):
        if isinstance(body[0].value.value, str):
            body = body[1:]

    operators = Counter()
    operands = Counter()
    tokens = tokenize.generate_tokens(io.StringIO(source).readline)
    for token in tokens:
        if not body[0].lineno <= token.start[0] <= body[-1].end_lineno:
            continue
        if token.type == tokenize.NAME:
            if keyword.iskeyword(token.string) and token.string not in {"True", "False", "None"}:
                operators[token.string] += 1
            else:
                operands[token.string] += 1
        elif token.type == tokenize.OP and token.string not in {"(", ")", "[", "]", "{", "}", ",", ":"}:
            operators[token.string] += 1
        elif token.type in {tokenize.NUMBER, tokenize.STRING}:
            operands[repr(ast.literal_eval(token.string))] += 1

    nodes = [node for statement in body for node in ast.walk(statement)]
    operators["<call>"] = sum(isinstance(node, ast.Call) for node in nodes)
    complexity = 1 + sum(isinstance(node, (ast.If, ast.IfExp, ast.For, ast.While, ast.comprehension)) for node in nodes)
    complexity += sum(len(node.values) - 1 for node in nodes if isinstance(node, ast.BoolOp))

    n1, n2 = len(operators), len(operands)
    N1, N2 = operators.total(), operands.total()
    vocabulary, length = n1 + n2, N1 + N2
    volume = length * math.log2(vocabulary)
    difficulty = (n1 / 2) * (N2 / n2)
    effort = difficulty * volume
    print(f"{method.name}: n1={n1}, n2={n2}, N1={N1}, N2={N2}, n={vocabulary}, N={length}")
    print(f"V={volume:.2f}, D={difficulty:.2f}, E={effort:.2f}, B={volume / 3000:.3f}, CC={complexity}")
    print("Operators:", sorted(operators.items()))
    print("Operands:", sorted(operands.items()))


if __name__ == "__main__":
    source = SOURCE.read_text(encoding="utf-8")
    engine = next(node for node in ast.parse(source).body if isinstance(node, ast.ClassDef) and node.name == "PollingEngine")
    for method in engine.body:
        if isinstance(method, ast.FunctionDef) and method.name in METHODS:
            measure(source, method)
