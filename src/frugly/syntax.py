"""Reads code with a real parser, tree-sitter, when someone fetched it with `frugly graph --parser`.

frugly itself needs nothing but Python. The parsers are ready-made files from PyPI, for this system and this Python.
Their names, sizes and checksums stand in `templates/parsers.json`, so a file that was changed is refused. They go to
the cache folder of the user, not into the project and not into Python. Without them, `graph.py` reads with patterns.

Each language has one query. It names what the parser should report: definitions, calls, and what extends what.
"""
from __future__ import annotations

import hashlib
import importlib
import json
import platform
import re
import shutil
import sys
import sysconfig
import tempfile
import zipfile
from pathlib import Path
from typing import NamedTuple

from .config import cache_dir

HOST = "https://files.pythonhosted.org/"
_loaded: dict[str, tuple | None] = {}


class Ref(NamedTuple):
    """A place where one thing names another."""
    kind: str      # calls, passes, inherits, implements, renders, mentions
    name: str
    on: str        # what stands before the dot, or its type as `:Type`
    line: int
    who: str = ""  # the type that this is about, when it stands outside of it


class Facts(NamedTuple):
    defs: list     # (name, kind, first line, last line, parent)
    refs: list     # Ref
    fields: list   # (type, field, type of the field), ("", variable, its type), ("()", function, its result)


# --- the languages ------------------------------------------------------------------------

_JS = """
(function_declaration name: (_) @name) @func
(generator_function_declaration name: (_) @name) @func
(class_declaration name: (_) @name) @class
(method_definition name: (_) @name) @func
(variable_declarator name: (identifier) @name value: [(arrow_function) (function_expression)]) @func
(variable_declarator name: (identifier) @name value: (call_expression
  arguments: (arguments [(arrow_function) (function_expression)]))) @func
(program (lexical_declaration (variable_declarator name: (identifier) @name) @value))
(program (export_statement (lexical_declaration (variable_declarator name: (identifier) @name) @value)))
(call_expression function: (identifier) @calls)
(call_expression function: (member_expression object: (_) @on property: (property_identifier) @calls))
(new_expression constructor: (identifier) @calls)
(arguments (identifier) @passes)
(arguments (member_expression object: (_) @on property: (property_identifier) @passes))
(jsx_opening_element name: (identifier) @renders)
(jsx_self_closing_element name: (identifier) @renders)
(import_specifier name: (_) @real alias: (_) @alias)
(variable_declarator name: (identifier) @var value: (new_expression constructor: (identifier) @type))
"""
# In TypeScript, the parser reads `await api.get<T>()` as a call of `await api.get`.
_TS = """
(call_expression function: (await_expression (identifier) @calls))
(call_expression function: (await_expression
  (member_expression object: (_) @on property: (property_identifier) @calls)))
(abstract_class_declaration name: (_) @name) @class
(interface_declaration name: (_) @name) @interface
(type_alias_declaration name: (_) @name) @type_
(enum_declaration name: (_) @name) @enum
(method_signature name: (_) @name) @func
(public_field_definition name: (_) @name value: (arrow_function)) @func
(extends_clause value: (identifier) @inherits)
(implements_clause (type_identifier) @implements)
(extends_type_clause type: (type_identifier) @inherits)
(required_parameter pattern: (identifier) @var type: (type_annotation (type_identifier) @type))
(required_parameter (accessibility_modifier) pattern: (identifier) @field
  type: (type_annotation (type_identifier) @type))
(optional_parameter pattern: (identifier) @var type: (type_annotation (type_identifier) @type))
(variable_declarator name: (identifier) @var type: (type_annotation (type_identifier) @type))
(public_field_definition name: (_) @field type: (type_annotation (type_identifier) @type))
(public_field_definition name: (_) @field value: (new_expression constructor: (identifier) @type))
"""
_C = """
(function_definition declarator: (function_declarator declarator: (identifier) @name)) @func
(function_definition declarator: (pointer_declarator declarator: (function_declarator declarator: (identifier) @name)))
  @func
(struct_specifier name: (type_identifier) @name body: (_)) @struct
(enum_specifier name: (type_identifier) @name body: (_)) @enum
(type_definition declarator: (type_identifier) @name) @type_
(call_expression function: (identifier) @calls)
(call_expression function: (field_expression argument: (_) @on field: (field_identifier) @calls))
"""
_JAVA_TYPES = "class_declaration interface_declaration enum_declaration record_declaration".split()

# language: (package, function that gives the grammar, query). A query names only what this grammar has.
_QUERIES: dict[str, tuple[str, str, str]] = {
    "python": ("python", "language", """
(class_definition name: (identifier) @name) @class
(function_definition name: (identifier) @name) @func
(module (expression_statement (assignment left: (identifier) @name) @value))
(class_definition superclasses: (argument_list (identifier) @inherits))
(class_definition superclasses: (argument_list (attribute attribute: (identifier) @inherits)))
(call function: (identifier) @calls)
(call function: (attribute object: (_) @on attribute: (identifier) @calls))
(call arguments: (argument_list (identifier) @passes))
(call arguments: (argument_list (attribute object: (_) @on attribute: (identifier) @passes)))
(aliased_import name: (dotted_name) @real alias: (identifier) @alias)
(typed_parameter (identifier) @var type: (type (identifier) @type))
(typed_default_parameter name: (identifier) @var type: (type (identifier) @type))
(assignment left: (identifier) @var right: (call function: (identifier) @type))
(assignment left: (identifier) @var type: (type (identifier) @type))
(assignment left: (attribute object: (identifier) @_self attribute: (identifier) @field)
  right: (call function: (identifier) @type))
(assignment left: (attribute object: (identifier) @_self attribute: (identifier) @field)
  type: (type (identifier) @type))
"""),
    "javascript": ("javascript", "language", _JS + """
(class_heritage (identifier) @inherits)
(field_definition property: (_) @name value: (arrow_function)) @func
(field_definition property: (_) @field value: (new_expression constructor: (identifier) @type))
"""),
    "typescript": ("typescript", "language_typescript", "\n".join(
        line for line in _JS.splitlines() if "jsx" not in line) + _TS),
    "tsx": ("typescript", "language_tsx", _JS + _TS),
    "go": ("go", "language", """
(function_declaration name: (identifier) @name) @func
(method_declaration receiver: (parameter_list (parameter_declaration type: [(type_identifier) @parent
  (pointer_type (type_identifier) @parent) (generic_type type: (type_identifier) @parent)
  (pointer_type (generic_type type: (type_identifier) @parent))])) name: (field_identifier) @name) @func
(type_spec name: (type_identifier) @name type: (struct_type)) @struct
(type_spec name: (type_identifier) @name type: (interface_type)) @interface
(type_spec name: (type_identifier) @name type: [(type_identifier) (qualified_type) (function_type) (map_type)
  (slice_type) (pointer_type) (array_type) (channel_type) (generic_type)]) @type_
(method_elem name: (field_identifier) @name) @func
(source_file (const_declaration (const_spec name: (identifier) @name) @value))
(source_file (var_declaration (var_spec name: (identifier) @name) @value))
(source_file (var_declaration (var_spec_list (var_spec name: (identifier) @name) @value)))
(import_spec name: (package_identifier) @package path: (_) @path)
(import_spec !name path: (_) @path)
(call_expression function: (identifier) @calls)
(call_expression function: (selector_expression operand: (_) @on field: (field_identifier) @calls))
(argument_list (identifier) @passes)
(argument_list (selector_expression operand: (_) @on field: (field_identifier) @passes))
(field_declaration !name type: (type_identifier) @inherits)
(field_declaration !name type: (pointer_type (type_identifier) @inherits))
(parameter_declaration name: (identifier) @var type: [(type_identifier) @type (pointer_type (type_identifier) @type)
  (qualified_type) @type (pointer_type (qualified_type) @type)])
(field_declaration name: (field_identifier) @field type: [(type_identifier) @type
  (pointer_type (type_identifier) @type) (qualified_type) @type
  (pointer_type (qualified_type) @type)])
(var_spec name: (identifier) @var type: [(type_identifier) @type (pointer_type (type_identifier) @type)
  (qualified_type) @type (pointer_type (qualified_type) @type)])
(short_var_declaration left: (expression_list . (identifier) @var) right: (expression_list . [
  (composite_literal type: [(type_identifier) @type (qualified_type) @type])
  (unary_expression operand: (composite_literal type: [(type_identifier) @type
    (qualified_type) @type]))
  (call_expression function: [(identifier) @made (selector_expression) @made])]))
(short_var_declaration left: (expression_list . (identifier) @var)
  right: (expression_list . (selector_expression) @from))
(function_declaration name: (identifier) @gives result: [(type_identifier) @type
  (pointer_type (type_identifier) @type) (qualified_type) @type (pointer_type (qualified_type) @type)])
(function_declaration name: (identifier) @gives result: (parameter_list . (parameter_declaration type: [
  (type_identifier) @type
  (pointer_type (type_identifier) @type) (qualified_type) @type (pointer_type (qualified_type) @type)])))
"""),
    "rust": ("rust", "language", """
(function_item name: (identifier) @name) @func
(function_signature_item name: (identifier) @name) @func
(struct_item name: (_) @name) @struct
(enum_item name: (_) @name) @enum
(union_item name: (_) @name) @union
(trait_item name: (_) @name) @trait
(type_item name: (_) @name) @type_
(mod_item name: (_) @name body: (_)) @mod
(const_item name: (_) @name) @value
(static_item name: (_) @name) @value
(impl_item type: [(type_identifier) @holder (generic_type type: (type_identifier) @holder)]) @inside
(impl_item trait: [(type_identifier) @implements (generic_type type: (type_identifier) @implements)
  (scoped_type_identifier name: (type_identifier) @implements)])
(call_expression function: (identifier) @calls)
(call_expression function: (field_expression value: (_) @on field: (field_identifier) @calls))
(call_expression function: (scoped_identifier path: (_) @on name: (identifier) @calls))
(parameter pattern: (identifier) @var type: [(type_identifier) @type (reference_type type: (type_identifier) @type)])
(field_declaration name: (field_identifier) @field type: [(type_identifier) @type
  (generic_type type_arguments: (type_arguments (type_identifier) @type))])
(let_declaration pattern: (identifier) @var type: (type_identifier) @type)
(let_declaration pattern: (identifier) @var value: (struct_expression name: (type_identifier) @type))
(let_declaration pattern: (identifier) @var value: (call_expression function: (scoped_identifier
  path: (identifier) @type)))
"""),
    "java": ("java", "language", "\n".join(
        f"({t} name: (identifier) @name) @{t.split('_')[0]}" for t in _JAVA_TYPES) + """
(method_declaration name: (identifier) @name) @func
(constructor_declaration name: (identifier) @name) @func
(method_invocation !object name: (identifier) @calls)
(method_invocation object: (_) @on name: (identifier) @calls)
(object_creation_expression type: (type_identifier) @calls)
(superclass (type_identifier) @inherits)
(super_interfaces (type_list (type_identifier) @implements))
(extends_interfaces (type_list (type_identifier) @inherits))
(formal_parameter type: (type_identifier) @type name: (identifier) @var)
(local_variable_declaration type: (type_identifier) @type declarator: (variable_declarator name: (identifier) @var))
(field_declaration type: (type_identifier) @type declarator: (variable_declarator name: (identifier) @field))
"""),
    "c": ("c", "language", _C),
    "cpp": ("cpp", "language", _C + """
(function_definition declarator: (function_declarator declarator: (field_identifier) @name)) @func
(function_definition declarator: (function_declarator declarator: (qualified_identifier
  scope: (_) @parent name: (identifier) @name))) @func
(class_specifier name: (type_identifier) @name body: (_)) @class
(namespace_definition name: (_) @name) @namespace
(base_class_clause (type_identifier) @inherits)
(call_expression function: (qualified_identifier scope: (_) @on name: (identifier) @calls))
(new_expression type: (type_identifier) @calls)
(parameter_declaration type: (type_identifier) @type declarator: [(identifier) @var
  (reference_declarator (identifier) @var) (pointer_declarator declarator: (identifier) @var)])
(field_declaration type: (type_identifier) @type declarator: [(field_identifier) @field
  (pointer_declarator declarator: (field_identifier) @field)])
"""),
    "ruby": ("ruby", "language", """
(class name: (_) @name) @class
(module name: (_) @name) @module
(method name: (_) @name) @func
(singleton_method name: (_) @name) @func
(superclass (constant) @inherits)
(call !receiver method: (identifier) @calls)
(call receiver: (_) @on method: (identifier) @calls)
(assignment left: (identifier) @var right: (call receiver: (constant) @type method: (identifier) @_new))
(assignment left: (instance_variable) @field right: (call receiver: (constant) @type method: (identifier) @_new))
"""),
    "csharp": ("c_sharp", "language", """
(class_declaration name: (_) @name) @class
(interface_declaration name: (_) @name) @interface
(struct_declaration name: (_) @name) @struct
(record_declaration name: (_) @name) @record
(enum_declaration name: (_) @name) @enum
(method_declaration name: (_) @name) @func
(constructor_declaration name: (_) @name) @func
(base_list (identifier) @inherits)
(invocation_expression function: (identifier) @calls)
(invocation_expression function: (member_access_expression expression: (_) @on name: (identifier) @calls))
(object_creation_expression type: (identifier) @calls)
(parameter type: (identifier) @type name: (identifier) @var)
(field_declaration (variable_declaration type: (identifier) @type (variable_declarator name: (identifier) @field)))
(property_declaration type: (identifier) @type name: (identifier) @field)
"""),
    "php": ("php", "language_php", """
(function_definition name: (_) @name) @func
(class_declaration name: (_) @name) @class
(interface_declaration name: (_) @name) @interface
(trait_declaration name: (_) @name) @trait
(enum_declaration name: (_) @name) @enum
(method_declaration name: (_) @name) @func
(base_clause (name) @inherits)
(class_interface_clause (name) @implements)
(function_call_expression function: (name) @calls)
(member_call_expression object: (_) @on name: (name) @calls)
(scoped_call_expression scope: (_) @on name: (name) @calls)
(object_creation_expression (name) @calls)
(simple_parameter type: (named_type (name) @type) name: (variable_name) @var)
(property_promotion_parameter type: (named_type (name) @type) name: (variable_name) @field)
(property_declaration type: (named_type (name) @type) (property_element name: (variable_name) @field))
"""),
    "kotlin": ("kotlin", "language", """
(class_declaration name: (_) @name) @class
(object_declaration name: (_) @name) @object
(function_declaration name: (_) @name) @func
(call_expression . (identifier) @calls)
(call_expression . (navigation_expression (_) @on (identifier) @calls .))
(delegation_specifier (constructor_invocation (user_type (identifier) @inherits)))
(delegation_specifier (user_type (identifier) @implements))
(class_parameter (identifier) @field (user_type (identifier) @type))
(parameter (identifier) @var (user_type (identifier) @type))
"""),
    "scala": ("scala", "language", """
(class_definition name: (_) @name) @class
(object_definition name: (_) @name) @object
(trait_definition name: (_) @name) @trait
(function_definition name: (_) @name) @func
(extends_clause type: (type_identifier) @inherits)
(call_expression function: (identifier) @calls)
(call_expression function: (field_expression value: (_) @on field: (identifier) @calls))
(class_parameter name: (identifier) @field type: (type_identifier) @type)
(parameter name: (identifier) @var type: (type_identifier) @type)
"""),
    "swift": ("swift", "language", """
(class_declaration name: (type_identifier) @name) @class
(protocol_declaration name: (type_identifier) @name) @protocol
(function_declaration name: (simple_identifier) @name) @func
(inheritance_specifier inherits_from: (user_type (type_identifier) @inherits))
(call_expression . (simple_identifier) @calls)
(call_expression . (navigation_expression target: (_) @on suffix: (navigation_suffix
  suffix: (simple_identifier) @calls)))
"""),
    "bash": ("bash", "language", """
(function_definition name: (word) @name) @func
(command name: (command_name (word) @calls))
"""),
}
ENDINGS = {end: name for name, ends in {
    "python": "py pyi", "javascript": "js jsx mjs cjs", "typescript": "ts mts cts vue svelte astro", "tsx": "tsx",
    "go": "go", "rust": "rs", "java": "java", "c": "c h", "cpp": "cc cpp cxx hpp hh", "ruby": "rb rake",
    "csharp": "cs", "php": "php", "kotlin": "kt kts", "scala": "scala", "swift": "swift", "bash": "sh bash",
}.items() for end in (f".{e}" for e in ends.split())}
_SIMPLE = frozenset("any bool byte error float32 float64 int int32 int64 rune string uint uint64".split())
_PAGE = (".vue", ".svelte", ".astro")
_BARE = ("java", "csharp", "kotlin", "scala", "swift", "cpp")  # a field needs no `this` in front
_HOLDS = frozenset("class interface struct trait enum record object protocol module namespace mod union type".split())
_SELF = re.compile(r"^(?:self|this|cls|\$this|@)(?:\.|->|\?\.)?")


# --- where the parsers are ----------------------------------------------------------------

def _tag() -> str:
    """The parsers belong to one Python version and one kind of computer."""
    return f"{sys.implementation.cache_tag}-{sysconfig.get_platform()}".replace("/", "-")


def home() -> Path:
    return cache_dir("parsers") / _tag()


def pinned() -> dict:
    return json.loads((Path(__file__).parent / "templates/parsers.json").read_text(encoding="utf-8"))


def mark() -> str:
    """Which reader fills the graph. Another one means: read all files again."""
    try:
        return (home() / "ready").read_text(encoding="utf-8").strip()
    except OSError:
        return "patterns"


def _wanted() -> str:
    packages = pinned()
    return "tree-sitter " + hashlib.sha256(json.dumps(
        {n: p["version"] for n, p in packages.items()}, sort_keys=True).encode()).hexdigest()[:12]


def _fits(name: str) -> bool:
    """Whether this ready-made file is for this Python and this system."""
    python, abi, systems = name[:-4].split("-")[-3:]
    now = sys.version_info
    if sys.implementation.name != "cpython" or not getattr(sys, "_is_gil_enabled", lambda: True)():
        return False
    if abi == "abi3":
        low = re.fullmatch(r"cp3(\d+)", python)
        if not low or now.minor < int(low[1]):
            return False
    elif (python, abi) != (f"cp3{now.minor}", f"cp3{now.minor}"):
        return False
    machine = {"amd64": "x86_64", "arm64": "aarch64"}.get(platform.machine().lower(), platform.machine().lower())
    if sys.platform == "win32":
        return systems == {"x86_64": "win_amd64", "aarch64": "win_arm64"}.get(machine)
    if sys.platform == "darwin":
        wanted = "arm64" if machine == "aarch64" else "x86_64"
        version = tuple(int(p) for p in (platform.mac_ver()[0] or "0").split(".")[:2])
        return any((m := re.fullmatch(rf"macosx_(\d+)_(\d+)_(?:{wanted}|universal2)", s))
                   and (int(m[1]), int(m[2])) <= version for s in systems.split("."))
    kind, version = platform.libc_ver()
    if kind == "glibc":
        have = tuple(int(p) for p in version.split(".")[:2])
        return any((m := re.fullmatch(rf"manylinux_(\d+)_(\d+)_{machine}", s)) and (int(m[1]), int(m[2])) <= have
                   for s in systems.split("."))
    return any(re.fullmatch(rf"musllinux_\d+_\d+_{machine}", s) for s in systems.split("."))


def plan() -> tuple[list[tuple[str, str, int, str]], list[str]]:
    """What to fetch for this computer as (package, address, size, checksum), and the packages without a file."""
    found, missing = [], []
    for name, package in pinned().items():
        pick = next((f for f in package["files"] if _fits(f[0].rsplit("/", 1)[-1])), None)
        if pick:
            found.append((name, *pick))
        else:
            missing.append(name)
    return found, missing


def _get(address: str, size: int) -> bytes:
    import urllib.request

    if not address.startswith(HOST):
        raise OSError(f"not an address of PyPI: {address}")
    with urllib.request.urlopen(address, timeout=60) as answer:
        return answer.read(size + 1)


def fetch() -> list[str]:
    """Fetch the parsers. All of them are checked before one is put in place. Returns what to tell the user."""
    from concurrent.futures import ThreadPoolExecutor

    if mark() == _wanted():
        return [f"The parsers are already here: {home()}"]
    files, missing = plan()
    if "tree-sitter" in missing:
        raise OSError(f"tree-sitter has no ready-made file for {_tag()}. The graph goes on with patterns.")
    with ThreadPoolExecutor(6) as pool:
        packed = list(pool.map(lambda f: _get(f[1], f[2]), files))
    for (name, _, size, digest), data in zip(files, packed, strict=True):
        if len(data) != size or hashlib.sha256(data).hexdigest() != digest:
            raise OSError(f"{name}: the file from PyPI is not the one that this frugly knows. Nothing changed.")
    target = home()
    with tempfile.TemporaryDirectory(dir=target.parent) as folder:
        fresh = Path(folder) / "new"
        for (name, *_), data in zip(files, packed, strict=True):
            wheel = Path(folder) / "wheel"
            wheel.write_bytes(data)
            with zipfile.ZipFile(wheel) as archive:
                for item in archive.namelist():
                    if item.startswith("/") or ".." in Path(item).parts:
                        raise OSError(f"{name}: unexpected path {item}")
                archive.extractall(fresh)
        (fresh / "ready").write_text(_wanted() + "\n", encoding="utf-8")
        if target.exists():
            shutil.rmtree(target)
        fresh.rename(target)
    _loaded.clear()
    total = sum(f[2] for f in files) / 1e6
    lines = [f"Fetched tree-sitter with {len(files) - 1} parsers from PyPI ({total:.1f} MB), "
             "checked them, and put them in",
             f"  {target}", "The next question to the graph reads the code again with them."]
    if missing:
        lines.append(f"No file for this computer, so patterns read these: {', '.join(missing)}")
    return lines


def drop() -> bool:
    found = home().exists()
    shutil.rmtree(home(), ignore_errors=True)
    _loaded.clear()
    return found


def _load(name: str):
    """(parser, query, cursor class) of a language, or None."""
    if mark() == "patterns":
        return None
    if name not in _loaded:
        _loaded[name] = None
        package, function, query = _QUERIES[name]
        place = str(home())
        sys.path.insert(0, place)
        try:
            core = importlib.import_module("tree_sitter")
            grammar = core.Language(getattr(importlib.import_module(f"tree_sitter_{package}"), function)())
            _loaded[name] = core.Parser(grammar), core.Query(grammar, query), core.QueryCursor
        except (ImportError, AttributeError, ValueError, OSError, SyntaxError, RuntimeError):
            pass  # patterns read this language
        finally:
            sys.path.remove(place)
    return _loaded[name]


# --- reading ------------------------------------------------------------------------------

def _script(text: str) -> str:
    """Only the script of a page, with every line where it was."""
    kept, inside = [], False
    lines = text.split("\n")
    if lines[0].strip() == "---":  # astro
        end = next((i for i in range(1, len(lines)) if lines[i].strip() == "---"), 0)
        return "\n".join([""] + lines[1:end])
    for line in lines:
        if inside and re.search(r"</script\s*>", line):
            inside = False
        kept.append(line if inside else "")
        if re.search(r"<script\b[^>]*>\s*$", line):
            inside = True
    return "\n".join(kept)


def read(text: str, ending: str) -> Facts | None:
    """What one file defines and names. None when there is no parser for it."""
    name = ENDINGS.get(ending)
    tools = _load(name) if name else None
    if not tools:
        return None
    parser, query, cursor = tools
    raw = (_script(text) if ending in _PAGE else text).encode("utf-8", "replace")

    def say(node) -> str:
        return raw[node.start_byte:node.end_byte].decode("utf-8", "replace")

    defs: dict[tuple, list] = {}
    refs, types, aliases, inside, packages = [], [], {}, [], {}
    for _, found in cursor(query).matches(parser.parse(raw).root_node):
        if "name" in found:
            kind = next(k for k in found if k not in ("name", "parent"))
            node, title = found[kind][0], say(found["name"][0]).strip("'\"")
            parent = say(found["parent"][0]) if "parent" in found else ""
            spot = (node.start_byte, title)
            if spot in defs and kind == "value":
                continue
            defs[spot] = [title, {"type_": "type"}.get(kind, kind), found["name"][0].start_point[0] + 1,
                          node.end_point[0] + 1, parent, node.start_byte, node.end_byte]
        elif "alias" in found:
            aliases[say(found["alias"][0])] = say(found["real"][0]).rsplit(".", 1)[-1]
        elif "path" in found:  # Go: the name in front of a type or a call stands for this folder
            parts = say(found["path"][0]).strip('"`').split("/")
            where, last = "/".join(parts[-3:]), parts[-1]
            if "package" in found:
                packages[say(found["package"][0])] = where
            else:  # the folder `stock_items` often holds the package `stockitems`
                packages[last] = packages[re.sub(r"[_\-.]", "", last)] = where
        elif "holder" in found:
            node = found["inside"][0]
            inside.append((node.start_byte, node.end_byte, say(found["holder"][0])))
        elif "from" in found:  # `handler := deps.Orders`
            types.append(("var", found["var"][0].start_byte, say(found["var"][0]), "=" + say(found["from"][0])))
        elif "type" in found or "made" in found:
            what = next(k for k in ("field", "gives", "var") if k in found)
            kind = say(found["type"][0]) if "type" in found else ""
            made = say(found["made"][0]) if "made" in found else ""
            place, _, last = (made or kind).rpartition(".")
            if made and not place:  # a function of this folder: its result says the type
                last = f"(){last}"
            elif made:  # by custom, NewStore gives a Store
                last = last[3:] if re.match(r"New[A-Z]", last) else ""
            kind = f"{place}#{last}" if place and last else last
            if last[:1].isupper() or name == "go" and last and last not in _SIMPLE:
                for node in found[what]:
                    types.append((what, node.start_byte, say(node).lstrip("$@"), kind))
        else:
            kind = next((k for k in found if k in ("calls", "passes", "inherits", "implements", "renders")), "")
            for node in found.get(kind, ()):
                on = say(found["on"][0]) if "on" in found else ""
                refs.append((node.start_byte, kind, say(node), on if len(on) <= 60 else "?", node.start_point[0] + 1))
    ordered = sorted(defs.values(), key=lambda d: (d[5], -d[6]))
    holders = [d for d in ordered if d[1] != "value"]
    for item in ordered:  # a method belongs to the type around it
        if not item[4]:
            item[4] = next((n for a, b, n in inside if a < item[5] and item[6] <= b), "") or next(
                (d[0] for d in _around(holders, item[5], item) if d[1] in _HOLDS or d[1] == "func"), "")
    def full(kind: str) -> str:
        place, mark, last = kind.rpartition("#")
        return f"{packages.get(place, place)}#{last}" if mark else aliases.get(kind, kind)

    scopes: dict[tuple, str] = {}
    fields, taken = [], []
    for what, at, title, kind in types:
        around = _around(holders, at)
        if what == "gives":
            fields.append(("()", title, full(kind)))
        elif what == "field":
            owner = next((d[0] for d in around if d[1] in _HOLDS), "") or next(
                (n for a, b, n in inside if a < at <= b), "")
            if owner:
                fields.append((owner, title, full(kind)))
        elif kind.startswith("="):
            taken.append((at, title, kind[1:], around))
        else:
            scopes[around[0][5] if around else -1, title] = full(kind)
            if not around:  # one object for the whole project, such as `export const store: Store = ...`
                fields.append(("", title, full(kind)))
    for at, title, value, around in taken:
        on = _receiver(value, around, next((d[4] for d in around if d[1] == "func" and d[4]), ""), scopes, fields,
                       {**aliases, **packages})
        if on.startswith(":") and around:
            scopes.setdefault((around[0][5], title), on[1:])
    result = []
    for at, kind, title, on, line in refs:
        if kind == "renders" and not title[:1].isupper():
            continue
        around = _around(holders, at)
        owner = next((d[4] for d in around if d[1] == "func" and d[4]), "") or next(
            (d[0] for d in around if d[1] in _HOLDS), "")
        who = "" if around else next((n for a, b, n in inside if a < at <= b), "")
        on = _receiver(on, around, owner, scopes, fields, {**aliases, **packages})
        if name in _BARE and owner and re.fullmatch(r"\w+", on):
            on = next((f":{t}" for o, f, t in fields if o == owner and f == on), on)
        result.append(Ref(kind, aliases.get(title, title), on, line, who if kind == "implements" else ""))
    if ending in _PAGE:
        result += tags(text)
    return Facts([tuple(d[:5]) for d in ordered], result, fields)


def _around(holders: list, at: int, but: list | None = None) -> list:
    """The definitions around a place, the inner one first."""
    return [d for d in reversed(holders) if d[5] <= at < d[6] and d is not but and (but is None or d[6] >= but[6])]


def _receiver(on: str, around: list, owner: str, scopes: dict, fields: list, aliases: dict) -> str:
    """What stands before the dot, as `:Type` where the code says its type."""
    if not on:
        return ""
    if on in ("self", "this", "cls", "$this", "super", "super()"):
        return f":{owner}" if owner else "?"
    for place in [*(d[5] for d in around), -1]:
        if (place, on.lstrip("$&*")) in scopes:
            return ":" + scopes[place, on.lstrip("$&*")]
    first, _, rest = on.replace("->", ".").replace("?.", ".").partition(".")
    first = first.lstrip("$&*")
    held = owner if _SELF.match(on) else next(
        (scopes[p, first] for p in [*(d[5] for d in around), -1] if (p, first) in scopes), "")
    if on.startswith("@") and not on.startswith("@@"):
        held, rest = owner, on[1:]
    if held and re.fullmatch(r"\w+", rest):
        kind = next((t for o, f, t in fields if o == held and f == rest), "")
        return f":{kind}" if kind else f":{held}.{rest}"  # the field may stand in another file
    made = re.fullmatch(r"(?:(\w+)\.)?New([A-Z]\w*)\(.*\)|(?:\(?new )?([A-Z]\w*)\(.*\)", on, re.S)
    if made and ")." not in on:  # `store.NewOrders(db).Save()`, `Orders(db).save()`
        place = aliases.get(made[1], made[1]) if made[1] else ""
        return f":{place}#{made[2]}" if place else f":{made[2] or aliases.get(made[3], made[3])}"
    return aliases.get(on, on) if re.fullmatch(r"[\w.:\\]+", on) else "?"


def tags(text: str) -> list[Ref]:
    """The components that the template of a page shows."""
    return [Ref("renders", m[1], "", text.count("\n", 0, m.start()) + 1)
            for m in re.finditer(r"<([A-Z]\w+)[\s/>]", text)]
