import ast, pathlib
for p in sorted(pathlib.Path("backend/app").rglob("*.py")):
    if p.name in ("__init__.py", "contracts.py"):
        continue
    out = []
    def sig(n, ind=""):
        kw = "async def" if isinstance(n, ast.AsyncFunctionDef) else "def"
        r = f" -> {ast.unparse(n.returns)}" if n.returns else ""
        out.append(f"{ind}{kw} {n.name}({ast.unparse(n.args)}){r}")
    def public(n):
        return isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and (not n.name.startswith("_") or n.name == "__init__")
    for n in ast.parse(p.read_text()).body:
        if public(n):
            sig(n)
        elif isinstance(n, ast.ClassDef):
            out.append(f"class {n.name}({', '.join(ast.unparse(b) for b in n.bases)})")
            for m in n.body:
                if public(m):
                    sig(m, "    ")
                elif isinstance(m, ast.AnnAssign):
                    out.append("    " + ast.unparse(m))
    if out:
        print(f"## {p}")
        print("\n".join(out))
        print()
