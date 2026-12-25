#!/usr/bin/env python3
"""Compare the tables, routes and flags in the README and docs/ with the source.

Standard library only. The package is read as text, never imported.
Exit status 1 on a difference.
"""
import ast
import json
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


def routers():
    """(file name, module tree, routes) of each router that create_app() mounts."""
    for node in ast.walk(function(tree(PKG / "__init__.py"), "create_app")):
        if isinstance(node, ast.ImportFrom) and any(a.name.startswith("make_") for a in node.names):
            module = tree(ROOT / (node.module.replace(".", "/") + ".py"))
            prefix = next((k.value.value for c in ast.walk(module) if isinstance(c, ast.Call)
                           and getattr(c.func, "id", "") == "APIRouter"
                           for k in c.keywords if k.arg == "prefix"), "")
            yield node.module.rsplit(".", 1)[1], module, routes_of(module, "router", prefix)


def mounted_routes():
    found = routes_of(function(tree(PKG / "__init__.py"), "create_app"), "app")
    for _, _, routes_ in routers():
        found |= routes_
    return found


def own_nodes(func):
    """The nodes of a function, without the nodes of its nested functions."""
    queue = list(func.body)
    while queue:
        node = queue.pop(0)
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            yield node
            queue.extend(ast.iter_child_nodes(node))


def is_websocket(func):
    return any(isinstance(d, ast.Call) and getattr(d.func, "attr", "") == "websocket"
               for d in func.decorator_list)


def language_default(expr, func, line, seen=()):
    """(languages that `expr` gives when the request names none, is it a constant)."""
    if isinstance(expr, ast.Constant):
        return ({expr.value} if isinstance(expr.value, str) else set()), True
    if isinstance(expr, ast.BoolOp):
        return language_default(expr.values[-1], func, line, seen)[0], False
    if isinstance(expr, ast.IfExp):
        return language_default(expr.orelse, func, line, seen)[0], False
    if isinstance(expr, ast.Call):
        default = next((k.value for k in expr.keywords if k.arg == "default"), None)
        if default is None and getattr(expr.func, "attr", "") == "get" and len(expr.args) == 2:
            default = expr.args[1]
        if default is not None:
            return language_default(default, func, line, seen)[0], False
    if isinstance(expr, ast.Name) and expr.id not in seen:
        params = func.args.args[len(func.args.args) - len(func.args.defaults):]
        values = [d for p, d in zip(params, func.args.defaults) if p.arg == expr.id]
        values += [n.value for n in own_nodes(func) if isinstance(n, ast.Assign) and n.lineno < line
                   and any(isinstance(t, ast.Name) and t.id == expr.id for t in n.targets)]
        found = set()
        for value in values:
            found |= language_default(value, func, line, (*seen, expr.id))[0]
        return found, all(isinstance(v, ast.Constant) for v in values)
    return set(), False


def language_column():
    rows = table("docs/api-compatibility.md", "## Routes")
    source = set()
    for name, module, routes_ in routers():
        calls = []  # (language, is a constant, is in a WebSocket handler)
        for func in ast.walk(module):
            if not isinstance(func, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            for node in own_nodes(func):
                if (isinstance(node, ast.Call) and getattr(node.func, "attr", "") in ("process_audio", "transcribe")
                        and getattr(node.func.value, "id", "") == "model"):
                    languages, fixed = language_default(node.args[1], func, node.lineno)
                    calls += [(lang, fixed, is_websocket(func)) for lang in languages]
        if not calls:
            continue
        cell = " / ".join(sorted({lang for lang, _, _ in calls}))
        sockets = [(lang, fixed) for lang, fixed, ws in calls if ws]
        if all(fixed for _, fixed, _ in calls):
            cell = f"always {cell}"
        elif sockets and all(fixed for _, fixed in sockets):
            cell += f"; the WebSocket routes always use {' / '.join(sorted({s for s, _ in sockets}))}"
        service = next((r[0] for r in rows if routes_ & set(r[1].split(", "))), name)
        source.add((service, cell))
    check("language column", {(r[0], r[2]) for r in rows}, source)


def rate_parameter(func):
    """How a WebSocket handler gets the sample rate, as docs/audio-formats.md says it."""
    nodes = list(own_nodes(func))
    strings = {n.value for n in nodes if isinstance(n, ast.Constant) and isinstance(n.value, str)}
    gets = [n for n in nodes if isinstance(n, ast.Call) and getattr(n.func, "attr", "") == "get"
            and n.args and isinstance(n.args[0], ast.Constant)]
    query = [n.args[0].value for n in gets
             if getattr(n.func.value, "attr", "") == "query_params" and "rate" in n.args[0].value]
    query += [a.arg for a in func.args.args if a.arg == "sample_rate"]
    keys = {n.args[0].value for n in gets}
    if query:
        return f"{query[0]} in the query string"
    if {"audio_format", "sample_rate"} <= keys and "StartRecognition" in strings:
        return "audio_format.sample_rate in StartRecognition"
    if {"rate=", "content-type", "start"} <= strings:
        return "rate= in content-type of the start message"
    if {"config", "sample_rate"} <= strings:
        return "config.sample_rate"
    fixed = {n.args[1].value for n in nodes if isinstance(n, ast.Call) and getattr(n.func, "id", "") == "AudioData"
             and isinstance(n.args[1], ast.Constant)}
    return f"always {' / '.join(map(str, sorted(fixed)))}"


def sample_rates():
    modules = {"Deepgram": "deepgram", "AssemblyAI": "assemblyai", "Kaldi": "kaldi_gstreamer",
               "Speechmatics": "speechmatics", "IBM Watson": "ibm_watson_stt",
               "AWS streaming": "aws_transcribe", "vosk": "vosk_server", "Azure": "azure_stt"}
    source = set()
    for name, module, _ in routers():
        for func in ast.walk(module):
            if (isinstance(func, ast.AsyncFunctionDef) and is_websocket(func)
                    and any(getattr(n, "id", "") == "AudioData" for n in own_nodes(func))):
                source.add((name, rate_parameter(func)))
    documented = {(modules.get(label, label), row[1])
                  for row in table("docs/audio-formats.md", "## WebSocket routes")
                  for label in row[0].split(", ")}
    check("sample rate parameters", documented, source)


def mqtt_topics():
    module = tree(PKG / "vosk_mqtt_server.py")
    source = {n.value for n in ast.walk(module) if isinstance(n, ast.Constant)
              and isinstance(n.value, str) and re.fullmatch(r"/[\w/]+", n.value)}
    page = "docs/api-compatibility.md"
    pid = re.search(r'pid="(\w+)"', (ROOT / page).read_text(encoding="utf-8")).group(1)
    rows = table(page, "## Bridges that you start from Python")
    check("MQTT topics", {r[0].removeprefix(pid) for r in rows}, source)
    init = function(function(module, "VoskMQTTBridge"), "__init__").args
    defaults = dict(zip([a.arg for a in init.args][-len(init.defaults):], init.defaults))
    check("MQTT default language", set(re.findall(r"default is (\w+)\.", " ".join(r[1] for r in rows))),
          {defaults["language"].value})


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
            entry = {k.value: v for k, v in zip(node.keys, node.values) if isinstance(k, ast.Constant)}
            if "tool_call_template" in entry:
                template = entry["tool_call_template"]
                call = {k.value: v for k, v in zip(template.keys, template.values)}
                url = call["url"].values[-1].value  # f"{base_url}/path"
                tools.add((entry["name"].value, f"{call['http_method'].value} {url}"))
    check("UTCP tools and HTTP calls", {(r[0], r[1]) for r in table("docs/ai-agents.md", "## UTCP")}, tools)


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
    text = (ROOT / "docs" / "transformers.md").read_text(encoding="utf-8")
    sections = {key for block in re.findall(r"^```json\n(.*?)^```", text, re.S | re.M)
                for key in json.loads(block)}
    check("transformer sections", sections, {k for k in source if k.endswith("_transformers")})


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


for step in (flags, routes, language_column, sample_rates, mqtt_topics,
             defaults_and_fields, config_keys, packaging, formats):
    step()
for error in errors:
    print(f"DIFF {error}")
print(f"differences: {len(errors)}")
sys.exit(1 if errors else 0)
