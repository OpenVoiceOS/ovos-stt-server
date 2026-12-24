#!/usr/bin/env python3
"""Compare the tables, routes and flags in the README and docs/ with the source.

Standard library only. The package is read as text, never imported.
Exit status 1 on a difference.
"""
import ast
import re
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PKG = ROOT / "ovos_stt_http_server"
PAGES = [ROOT / "README.md", *sorted((ROOT / "docs").glob("*.md"))]
errors = []


def check(what, documented, source):
    if documented != source:
        errors.append(f"{what}\n  docs only:   {sorted(documented - source)}"
                      f"\n  source only: {sorted(source - documented)}")
    print(f"{what}: {len(source)} compared")


def tree(path):
    return ast.parse(path.read_text(encoding="utf-8"))


def function(module, name):
    return next(n for n in ast.walk(module)
                if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and n.name == name)


def table(page, heading):
    """Rows of the first table under `heading`, as lists of cells without backticks."""
    text = (ROOT / page).read_text(encoding="utf-8")
    section = re.split(r"^## ", text.split(heading + "\n", 1)[1], flags=re.M)[0]
    rows = []
    for line in section.splitlines():
        if line.startswith("|"):
            rows.append([c.strip().replace("`", "") for c in line.strip("|").split("|")])
        elif rows:
            break
    return rows[2:]


def routes_of(module, owner, prefix=""):
    found = set()
    for node in ast.walk(module):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        for dec in node.decorator_list:
            if (isinstance(dec, ast.Call) and isinstance(dec.func, ast.Attribute)
                    and isinstance(dec.func.value, ast.Name) and dec.func.value.id == owner):
                verb = {"websocket": "WS"}.get(dec.func.attr, dec.func.attr.upper())
                if verb in ("GET", "POST", "DELETE", "WS"):
                    found.add(f"{verb} {prefix}{dec.args[0].value}")
    return found


def mounted_routes():
    core = tree(PKG / "__init__.py")
    create_app = function(core, "create_app")
    found = routes_of(create_app, "app")
    for node in ast.walk(create_app):
        if isinstance(node, ast.ImportFrom) and any(a.name.startswith("make_") for a in node.names):
            module = tree(ROOT / (node.module.replace(".", "/") + ".py"))
            prefix = next((k.value.value for c in ast.walk(module) if isinstance(c, ast.Call)
                           and getattr(c.func, "id", "") == "APIRouter"
                           for k in c.keywords if k.arg == "prefix"), "")
            found |= routes_of(module, "router", prefix)
    return found


def flags():
    source = set()
    for node in ast.walk(tree(PKG / "__main__.py")):
        if isinstance(node, ast.Call) and getattr(node.func, "attr", "") == "add_argument":
            kw = {k.arg: k.value.value for k in node.keywords if isinstance(k.value, ast.Constant)}
            if kw.get("required"):
                default = "required"
            elif kw.get("action") == "store_true":
                default = "off"
            else:
                default = str(kw.get("default", "none"))
            source.add((node.args[0].value, default))
    documented = {(r[0], r[1]) for r in table("docs/configuration.md", "## Command flags")}
    check("command flags", documented, source)
    names = {f for f, _ in source}
    for page in PAGES:
        for line in page.read_text(encoding="utf-8").splitlines():
            if "ovos-stt-server --" in line or line.startswith(("CMD [", "ENTRYPOINT [")):
                for flag in re.findall(r"(?<![\w-])--[a-z][a-z-]*", line):
                    if flag not in names:
                        errors.append(f"{page.name}: unknown server flag {flag}")


def routes():
    source = mounted_routes()
    pattern = re.compile(r"`((?:GET|POST|DELETE|WS) /[^`\s]*)`")
    documented = set()
    for name in ("http-api.md", "api-compatibility.md"):
        documented |= set(pattern.findall((ROOT / "docs" / name).read_text(encoding="utf-8")))
    check("routes", documented, source)
    paths = {r.split(" ", 1)[1] for r in source} | {"/mcp", "/docs", "/"}
    urls = re.compile(r"(?:localhost|127\.0\.0\.1):8080(/[\w\-./:{}]*)")
    count = 0
    for page in PAGES:
        for path in urls.findall(page.read_text(encoding="utf-8")):
            count += 1
            base = path.rstrip("/") or "/"
            if not any(p == base or p.startswith(base + "/") for p in paths):
                errors.append(f"{page.name}: no route at {path}")
    for row in table("docs/voice-pihole.md", "## Paths"):
        count += 1
        if not any(p.startswith(row[2]) for p in paths):
            errors.append(f"voice-pihole.md: no route at {row[2]}")
    print(f"URL paths: {count} compared")


def defaults_and_fields():
    core = tree(PKG / "__init__.py")
    query = {c.args[0].value: str(c.args[1].value)
             for c in ast.walk(function(core, "get_stt")) if isinstance(c, ast.Call)
             and getattr(c.func, "attr", "") == "get" and len(c.args) == 2
             and getattr(c.func.value, "attr", "") == "query_params"
             and isinstance(c.args[1], ast.Constant)}
    rows = {r[0]: r[1] for r in table("docs/http-api.md", "## `/stt`")}
    check("/stt parameters", set(rows), set(query) | {"lang"})
    check("/stt defaults", {(k, v) for k, v in rows.items() if k != "lang"}, set(query.items()))

    fields = set()
    for node in function(core, "SttJsonRequest").body:
        value = node.value
        if value is None:
            default = "required"
        elif isinstance(value, ast.Call):
            default = str(value.args[0].value)
        else:
            default = "the configured lang" if value.value is None else str(value.value)
        fields.add((node.target.id, default))
    check("/stt/json fields", {(r[0], r[1]) for r in table("docs/http-api.md", "## `/stt/json`")}, fields)

    tool = function(tree(PKG / "mcp_server.py"), "transcribe")
    args = set()
    for arg, default in zip(tool.args.args, tool.args.defaults):
        value = default.value
        text = "none" if value is None else f'"{value}"' if isinstance(value, str) else str(value)
        args.add((arg.arg, text))
    check("MCP arguments", {(r[0], r[1]) for r in table("docs/ai-agents.md", "## The `transcribe` tool")}, args)

    tools = set()
    for node in ast.walk(tree(PKG / "utcp.py")):
        if isinstance(node, ast.Dict):
            keys = [k.value for k in node.keys if isinstance(k, ast.Constant)]
            if "tool_call_template" in keys:
                tools.add(node.values[keys.index("name")].value)
    check("UTCP tools", {r[0] for r in table("docs/ai-agents.md", "## UTCP")}, tools)


def config_keys():
    source = set()
    text = (PKG / "__init__.py").read_text(encoding="utf-8")
    for node in ast.walk(tree(PKG / "__init__.py")):
        if (isinstance(node, ast.Call) and getattr(node.func, "attr", "") == "get"
                and isinstance(node.func.value, ast.Call)
                and getattr(node.func.value.func, "id", "") == "Configuration"):
            source.add(node.args[0].value)
    if "OVOSLangTranslationFactory" in text:
        source.add("language.translation_module")
    check("configuration keys", {r[0] for r in table("docs/configuration.md", "## Configuration keys")}, source)


def packaging():
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    extras = {k for k in project["optional-dependencies"] if not k.startswith("test")}
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    check("extras", {r[0] for r in table("README.md", "## Install")}, extras)
    check("console script", set(re.findall(r"The command is `([^`]+)`", text)), set(project["scripts"]))


def formats():
    for node in tree(PKG / "audio_utils.py").body:
        if isinstance(node, ast.Assign) and node.targets[0].id == "_COMPRESSED_EXTENSIONS":
            source = ast.literal_eval(node.value)
    text = (ROOT / "docs" / "audio-formats.md").read_text(encoding="utf-8")
    line = text.split("decode these extensions:\n\n", 1)[1].split("\n", 1)[0]
    check("compressed extensions", set(re.findall(r"`(\w+)`", line)), source)


for step in (flags, routes, defaults_and_fields, config_keys, packaging, formats):
    step()
for error in errors:
    print(f"DIFF {error}")
print(f"differences: {len(errors)}")
sys.exit(1 if errors else 0)
