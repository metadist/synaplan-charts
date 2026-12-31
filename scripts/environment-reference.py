#!/usr/bin/env python3
"""Write docs/environment-variables.md from a checkout of metadist/synaplan.

    python3 scripts/environment-reference.py --app ../synaplan

The list is built from what the application itself says about its variables:

* backend/.env.example: every variable with the comment above it
* the settings page schema (a test snapshot): every admin setting with its
  description and default
* the tables in docs/*.md: stored settings and variables with their meaning
* the code and the image's start scripts: every name that is read

scripts/environment-reference.toml holds what those sources cannot know: the
chart value that sets a variable, and a comment where the application has
none. The run fails when a variable is left without a comment, or when the
chart sets a variable this list does not place.

Python 3.11 or newer, standard library only.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
DATA = Path(__file__).with_suffix(".toml")
OUT = REPO / "docs" / "environment-variables.md"
HELPERS = REPO / "charts" / "synaplan" / "templates" / "_helpers.tpl"
TEMPLATES = REPO / "charts" / "synaplan" / "templates"

NAME = r"[A-Z][A-Z0-9_]*"
SECRET_NAME = re.compile(
    r"(_API_KEY$|_SECRET$|_SECRET_KEY$|_PASSWORD$|_TOKEN$|_PRIVATE_KEY$|_ACCESS_TOKEN$"
    r"|_DSN$|^APP_SECRET$|_WEBHOOK_URL$|_API_SECRET$|_CLIENT_SECRET$|_SIGNING_KEY$)"
)
MAX_COMMENT = 520
MODULE_GATE = (
    "Gate of the optional module \"{label}\". While the module is not set up, `true` makes its API routes "
    "answer 404 `feature_not_configured` instead of failing when used."
)


@dataclass
class Entry:
    name: str
    text: str = ""
    default: str | None = None
    secret: bool = False
    source: str = ""
    section: str = ""
    block: int | None = None  # variables that share one comment in the template
    stored: str | None = None  # GROUP.SETTING behind a CONFIG_ or FEATURE_ name
    options: list[str] = field(default_factory=list)


def fail(message: str) -> None:
    sys.exit(f"environment-reference: {message}")


def flatten(text: str) -> str:
    """One line of Markdown table text."""
    text = re.sub(r"\s+", " ", text).strip()
    # A link into the application's own docs has no target here: keep its words.
    text = re.sub(r"\[([^\]]+)\]\((?!https?://)[^)]*\)", r"\1", text)
    return text.replace("|", "\\|")


def shorten(text: str) -> str:
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) <= MAX_COMMENT:
        return text
    cut = text[:MAX_COMMENT]
    stop = max(cut.rfind(". "), cut.rfind(": "))
    cut = cut[: stop + 1] if stop > MAX_COMMENT // 3 else cut.rsplit(" ", 1)[0] + " …"
    return cut + " More in `backend/.env.example`."


def sentences(lines: list[str]) -> str:
    """Join the lines of a comment block. A short line that ends without punctuation ends a thought."""
    out: list[str] = []
    # Rule lines and the rules around a title are decoration; ticket numbers mean nothing to an operator.
    lines = [re.sub(r"^[─━=-]{2,}\s*|\s*[─━=-]{3,}$", "", line.strip()) for line in lines]
    lines = [re.sub(r"\s*\((?:issue #\d+|Epic [\d.]+)\)", "", line) for line in lines]
    for index, line in enumerate(lines):
        line = re.sub(r"^[*-]\s+", "", line.strip())
        if not line:
            continue
        following = lines[index + 1].strip() if index + 1 < len(lines) else ""
        ends = line[-1] in ".:;,!?)"
        if not ends and (len(line) < 58 or re.match(r"^[*-]\s", following)) and (following == "" or re.match(r"^[*-]\s|^[A-Z0-9`]", following)):
            line += "."
        out.append(line)
    return " ".join(out)


def code(value: str) -> str:
    value = value.replace("`", "'")
    return f"`{value}`" if value != "" else ""


# --------------------------------------------------------------------------
# The application's sources
# --------------------------------------------------------------------------


def read_template(app: Path) -> tuple[dict[str, Entry], list[str]]:
    """backend/.env.example: name -> entry, and the section titles in order."""
    lines = (app / "backend" / ".env.example").read_text(encoding="utf-8").split("\n")
    entries: dict[str, Entry] = {}
    sections: list[str] = []
    section = "General"
    sub = ""
    comment: list[str] = []
    block = 0
    last_text = ""
    variable = re.compile(rf"^(#\s?)?({NAME})=(.*)$")
    for index, raw in enumerate(lines):
        line = raw.rstrip()
        banner = re.match(r"^# (\d+)\. (.+)$", line)
        if banner and index > 0 and lines[index - 1].startswith("# ===="):
            section = banner.group(2).split("(")[0].strip().capitalize().replace("Ai ", "AI ")
            sub = ""
            comment = []
            continue
        heading = re.match(r"^# --- (.+?)(?: ---)?\s*$", line)
        if heading:
            sub = heading.group(1).strip(" -").split(". ")[0]
            comment = []
            continue
        if line.startswith("# ====") or line == "#":
            continue
        match = variable.match(line)
        # A commented-out variable has no space inside its value; prose does.
        if match and match.group(1) and re.search(r"\s", match.group(3).split("   #")[0].strip()):
            quoted = re.fullmatch(r'"[^"]*"|\'[^\']*\'', match.group(3).strip())
            if not quoted:
                match = None
        if match:
            name, value = match.group(2), match.group(3).strip()
            inline = ""
            if "   #" in value:
                value, inline = (part.strip() for part in value.split("   #", 1))
            if comment:
                block += 1
                last_text = sentences(comment)
                comment = []
            text = inline or last_text or sub
            if name in entries:
                # Named twice in the template: keep the first place, add the second comment.
                if text and text not in entries[name].text:
                    entries[name].text = (entries[name].text + " " + text).strip()
                continue
            entries[name] = Entry(
                name=name,
                text=text,
                default=value if not match.group(1) else ("" if value == "" else f"unset; example {value}"),
                source="template",
                section=sub or section,
                block=None if inline else block,
            )
            if entries[name].section not in sections:
                sections.append(entries[name].section)
            continue
        if line.startswith("#"):
            comment.append(line.lstrip("#").strip())
            continue
        if line == "":
            comment = []
            last_text = ""
    return entries, sections


def read_template_definitions(app: Path) -> dict[str, str]:
    """A comment block of the template that explains its variables one by one.

    Two shapes: an indented list (`#   NAME   text`, continued on deeper lines)
    and a paragraph that opens with the name (`# NAME: text`).
    """
    found: dict[str, str] = {}
    name: str | None = None
    listed = False
    for raw in (app / "backend" / ".env.example").read_text(encoding="utf-8").splitlines():
        body = raw[1:] if raw.startswith("#") else None
        if body is None or not body.strip() or re.fullmatch(r"[\s=#*-]+", body):
            name = None  # the end of the block, or a decorative rule
            continue
        item = re.match(r"^ {2,}([A-Z][A-Z0-9_]{3,}) +(\S.*)$", body)
        paragraph = re.match(r"^ ([A-Z][A-Z0-9_]{3,}): (\S.*)$", body)
        if item or paragraph:
            match = item or paragraph
            name, listed = match.group(1), bool(item)
            found.setdefault(name, match.group(2).strip())
        elif name and (body.startswith(" " * 10) if listed else body.startswith(" ") and not body.startswith("  ")):
            found[name] += " " + body.strip()
        else:
            name = None
    return {key: text[0].upper() + text[1:].rstrip(".;") + "." for key, text in found.items()}


def read_schema(app: Path) -> dict[str, dict]:
    """The settings page: field key -> definition, from the characterization snapshot."""
    path = app / "backend" / "tests" / "Characterization" / "__snapshots__" / "system_config_schema.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    fields: dict[str, dict] = {}
    for scenario in data.values():
        for key, definition in (scenario.get("fields") or {}).items():
            fields.setdefault(key, definition)
    return fields


def read_doc_tables(app: Path) -> dict[str, dict]:
    """Rows of the docs' tables that name a variable or a stored setting."""

    def cells(line: str) -> list[str] | None:
        line = line.strip()
        if not line.startswith("|"):
            return None
        return [part.strip() for part in re.split(r"(?<!\\)\|", line.strip("|"))]

    rows: dict[str, dict] = {}
    for path in sorted((app / "docs").rglob("*.md")):
        lines = path.read_text(encoding="utf-8").split("\n")
        index = 0
        while index < len(lines):
            head = cells(lines[index])
            if not (head and index + 1 < len(lines) and re.match(r"^\s*\|?\s*:?-{2,}", lines[index + 1])):
                index += 1
                continue
            lowered = [h.lower() for h in head]

            def column(*names: str) -> int | None:
                for wanted in names:
                    for position, title in enumerate(lowered):
                        if wanted in title:
                            return position
                return None

            default_at = column("default")
            text_at = column("description", "meaning", "what it does", "effect", "purpose", "notes", "what")
            index += 2
            while index < len(lines) and (row := cells(lines[index])):
                keys = [m.group(1) for m in re.finditer(rf"`({NAME})(?:=[^`]*)?`", row[0]) if len(m.group(1)) > 2]
                keys += [f"{m.group(1)}.{m.group(2)}" for m in re.finditer(rf"`({NAME})\s*(?:/|\.)\s*([A-Za-z0-9_.]+)`", row[0])]
                for extra in row[1:3]:
                    # A cell that holds the name and nothing else. A sentence that mentions a variable does not describe it.
                    if re.fullmatch(r"(?:`[^`]+`[\s,/]*)+", extra):
                        keys += [m.group(1) for m in re.finditer(r"`((?:CONFIG|FEATURE)_[A-Z0-9_]+)`", extra)]
                text = row[text_at] if text_at is not None and text_at < len(row) else row[-1]
                default = row[default_at] if default_at is not None and default_at < len(row) else None
                for key in dict.fromkeys(keys):
                    rows.setdefault(key, {"text": text, "default": default, "file": path.name})
                index += 1
    return rows


def read_code(app: Path) -> dict[str, str | None]:
    """Names the application and the image's start scripts read: name -> script default."""
    found: dict[str, str | None] = {}
    patterns = [
        r"%env\((?:[a-z_]+:)*(" + NAME + r")\)%",
        r"\benv\((" + NAME + r")\)\s*:",
        r"\benv:\s*'(" + NAME + r")'",
        r"\$_(?:ENV|SERVER)\[\s*'(" + NAME + r")'\s*\]",
        r"getenv\(\s*'(" + NAME + r")'\s*\)",
    ]
    backend = app / "backend"
    files = [*backend.glob("src/**/*.php"), *backend.glob("config/**/*.yaml"), *backend.glob("config/**/*.php"), *backend.glob("public/*.php")]
    for path in files:
        text = path.read_text(encoding="utf-8", errors="replace")
        for pattern in patterns:
            for match in re.finditer(pattern, text):
                found.setdefault(match.group(1), None)
    image = app / "_docker" / "backend"
    for path in sorted(image.rglob("*")):
        if not path.is_file() or "tests" in path.parts or path.name == "Dockerfile":
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        for match in re.finditer(r"\$\{(" + NAME + r"):?[-=]([^}]*)\}", text):
            found.setdefault(match.group(1), None)
            if found[match.group(1)] is None and "$" not in match.group(2):
                found[match.group(1)] = match.group(2).strip("\"'")
        for match in re.finditer(r"\{\$(" + NAME + r")(?::([^}]*))?\}", text):
            found.setdefault(match.group(1), None)
            if found[match.group(1)] is None and match.group(2):
                found[match.group(1)] = match.group(2)
    return {name: value for name, value in found.items() if len(name) > 2}


def read_groups(app: Path) -> tuple[list[str], list[str]]:
    """ConfigEnvOverride: the groups CONFIG_* reaches, and the keys it leaves out."""
    text = (app / "backend" / "src" / "Model" / "ConfigEnvOverride.php").read_text(encoding="utf-8")

    def constant(name: str) -> list[str]:
        body = re.search(name + r" = \[(.*?)\];", text, re.S)
        if not body:
            fail(f"ConfigEnvOverride::{name} not found")
        return re.findall(r"'([A-Za-z0-9_.]+)'", body.group(1))

    return constant("OVERRIDABLE_GROUPS"), constant("EXCLUDED_KEYS")


def read_stored_pairs(app: Path, groups: list[str]) -> set[str]:
    """GROUP.SETTING the code reads or seeds, for the groups CONFIG_* reaches.

    Only a call that names both is taken: a group and a setting side by side in
    a plain list mean something else (the group list itself, prompt topics).
    """
    pairs: set[str] = set()
    alternation = "|".join(sorted(groups, key=len, reverse=True))
    setting = r"'([A-Z][A-Z0-9_]*(?:\.[A-Za-z0-9_]+)*)'"
    call = r"(?:getValue|setValue|pinned|deleteValue|forced|isPinned|envVarFor|isOverridable|seed\w*|ensure\w*|insertIfMissing|upsert\w*)\("
    for path in (app / "backend" / "src").rglob("*.php"):
        text = path.read_text(encoding="utf-8", errors="replace")
        owner = re.search(r"const (?:string )?(?:CONFIG_)?GROUP = '(" + alternation + r")';", text)
        constants = dict(re.findall(r"const (?:string )?(\w+) = " + setting + ";", text))
        for match in re.finditer(call + r"[^;\n]*?'(" + alternation + r")',\s*" + setting, text):
            pairs.add(f"{match.group(1)}.{match.group(2)}")
        for match in re.finditer(r"'group' => '(" + alternation + r")',\s*'setting' => " + setting, text):
            pairs.add(f"{match.group(1)}.{match.group(2)}")
        if not owner:
            continue
        for match in re.finditer(call + r"[^;\n]*?(?:self|static)::(?:CONFIG_)?GROUP,\s*(?:" + setting + r"|(?:self|static)::(\w+))", text):
            value = match.group(1) or constants.get(match.group(2))
            if value:
                pairs.add(f"{owner.group(1)}.{value}")
        # A config class names its settings as KEY_* (or SETTING_*) constants.
        for constant, value in constants.items():
            if constant.startswith(("KEY_", "SETTING_")):
                pairs.add(f"{owner.group(1)}.{value}")
    # A constant that ends in "_" is a prefix (MODULES.GATE_<ID>), not a setting.
    return {pair for pair in pairs if pair.split(".", 1)[1] not in groups and not pair.endswith("_")}


def read_modules(app: Path) -> dict[str, str]:
    """Optional modules: id -> English name."""
    names: dict[str, str] = {}
    for path in (app / "frontend" / "src" / "i18n" / "locales" / "en").glob("*.json"):
        modules = json.loads(path.read_text(encoding="utf-8")).get("modules")
        if isinstance(modules, dict):
            names.update({key: value["label"] for key, value in modules.items() if isinstance(value, dict) and "label" in value})
    found: dict[str, str] = {}
    for path in (app / "backend" / "src" / "Module").rglob("*Module.php"):
        match = re.search(r"const (?:string )?ID = '([a-z0-9_]+)'", path.read_text(encoding="utf-8"))
        if match:
            found[match.group(1)] = names.get(match.group(1), match.group(1))
    return dict(sorted(found.items()))


# --------------------------------------------------------------------------
# The chart
# --------------------------------------------------------------------------


def read_chart() -> dict:
    helpers = HELPERS.read_text(encoding="utf-8")
    pin_map = re.search(r'define "synaplan.featurePinMap" -}}\n(.*?)\n{{- end }}', helpers, re.S)
    groups = re.search(r"\{\{- \$groups := list (.*?) \}\}", helpers)
    since = re.search(r"\{\{- \$groupSince := dict (.*?) \}\}", helpers)
    pin_since = re.search(r"with index \(dict ((?:\"[A-Z_]+\" \"[0-9.]+\" ?)+)\) \(upper", helpers)
    base = re.search(r'semverCompare ">=([0-9.]+)-0" \$tag\)\) \}\}\n\{\{- fail \(printf "settings', helpers)
    if not (pin_map and groups and since and pin_since and base):
        fail("templates/_helpers.tpl no longer has the shape this script reads")

    def pairs(text: str) -> dict[str, str]:
        items = re.findall(r'"([^"]+)"', text)
        return dict(zip(items[0::2], items[1::2]))

    emitted: set[str] = set()
    for path in sorted(TEMPLATES.rglob("*")):
        if not path.is_file():
            continue
        text = path.read_text(encoding="utf-8")
        emitted.update(re.findall(r"(?m)^\s*- name: (" + NAME + r")\s*$", text))
        emitted.update(re.findall(r'\(list "(' + NAME + r')" "[A-Za-z0-9]+" "[a-z0-9-]+"\)', text))
        emitted.update(re.findall(r'"env" "(' + NAME + r')"', text))
    oidc = re.search(r"\$oidcEnv := dict(.*?)\}\}", helpers, re.S)
    emitted.update(re.findall(r'"(' + NAME + r')"', oidc.group(1) if oidc else ""))
    runtime = re.search(r'define "synaplan.phpRuntimeEnv".*?\$map := dict (.*?) \}\}', helpers, re.S)
    emitted.update(pairs(runtime.group(1)).values() if runtime else [])
    feature_keys = dict(line.split(": ") for line in pin_map.group(1).strip().split("\n"))
    emitted.update(feature_keys.values())
    return {
        "features": {variable: key for key, variable in feature_keys.items()},
        "groups": re.findall(r'"([A-Z_0-9]+)"', groups.group(1)),
        "since": pairs(since.group(1)),
        "pin_since": pairs(pin_since.group(1)),
        "base": base.group(1),
        "emitted": {name for name in emitted if len(name) > 2},
    }


def app_reference(app: Path) -> str:
    def git(*arguments: str) -> str:
        return subprocess.run(["git", "-C", str(app), *arguments], capture_output=True, text=True, check=False).stdout.strip()

    commit = git("rev-parse", "--short=9", "HEAD")
    branch = git("rev-parse", "--abbrev-ref", "HEAD")
    tag = git("describe", "--tags", "--abbrev=0", "--match", "v[0-9]*")
    if not commit:
        return "an unversioned copy"
    where = f"branch `{branch}`, commit `{commit}`" if branch and branch != "HEAD" else f"commit `{commit}`"
    return where + (f", after release {tag.lstrip('v')}" if tag else "")


# --------------------------------------------------------------------------
# Putting the list together
# --------------------------------------------------------------------------


def split_stored(variable: str, prefix: str, groups: list[str]) -> str | None:
    """CONFIG_MESSAGES_GATEWAY_UPSTREAM_URL -> MESSAGES_GATEWAY.UPSTREAM_URL."""
    rest = variable[len(prefix) :]
    for group in sorted(groups, key=len, reverse=True):
        if rest.startswith(group + "_"):
            return f"{group}.{rest[len(group) + 1 :]}"
    return None


def variable_for(prefix: str, stored: str) -> str:
    return prefix + re.sub(r"[^A-Za-z0-9]+", "_", stored).strip("_").upper()


def build(app: Path, data: dict) -> dict:
    template, sections = read_template(app)
    definitions = read_template_definitions(app)
    schema = read_schema(app)
    tables = read_doc_tables(app)
    read = read_code(app)
    groups, excluded = read_groups(app)
    chart = read_chart()
    notes: dict[str, str] = data.get("notes", {})
    defaults: dict[str, str] = data.get("defaults", {})
    not_settings: dict[str, str] = data.get("not_settings", {})
    hidden: set[str] = set(data.get("hidden", {}).get("names", [])) | set(not_settings)
    internal_topics: dict[str, dict[str, str]] = data.get("internal", {})
    internal: set[str] = {name for names in internal_topics.values() for name in names}
    containers: dict[str, dict[str, str]] = data.get("containers", {})
    named: dict[str, str] = data.get("named_switches", {})
    feature_groups = sorted(set(groups) | set(data.get("feature_groups", {}).get("names", [])))
    chart_values: dict[str, str] = {}
    chart_topics: dict[str, list[str]] = {}
    for topic, mapping in data.get("chart", {}).items():
        chart_topics[topic] = list(mapping)
        chart_values.update(mapping)

    if sorted(chart["groups"]) != sorted(groups):
        missing = sorted(set(groups) - set(chart["groups"]))
        extra = sorted(set(chart["groups"]) - set(groups))
        fail(f"the chart's settings groups differ from ConfigEnvOverride::OVERRIDABLE_GROUPS (missing {missing}, extra {extra})")

    def comment(name: str, *fallbacks: str | None) -> str:
        if name in notes:
            return notes[name]
        for text in fallbacks:
            if text and text.strip() and text.strip() not in {"-", "–"}:
                return shorten(text)
        return ""

    def is_secret(name: str, definition: dict | None = None) -> bool:
        if name in data.get("not_secret", {}).get("names", []):
            return False
        value = template[name].default if name in template else ""
        if re.search(r"://[^/\s:@]+:[^/\s@]+@", value or ""):
            return True  # an address that carries a password
        return bool(definition and definition.get("sensitive")) or bool(SECRET_NAME.search(name))

    # A field the settings page stores without naming a group lives in the default group, under its own name.
    row = (app / "backend" / "src" / "Service" / "Admin" / "SystemConfig" / "DatabaseRow.php").read_text(encoding="utf-8")
    default_group = re.search(r"DEFAULT_GROUP = '([A-Z0-9_]+)'", row)
    if not default_group:
        fail("DatabaseRow::DEFAULT_GROUP not found in the application")

    def stored_row(key: str, definition: dict) -> str | None:
        if definition.get("source") != "database" or definition.get("managedBy"):
            return None
        return f"{definition.get('dbGroup') or default_group.group(1)}.{definition.get('dbKey') or key}"

    # -- switches: FEATURE_* ------------------------------------------------
    switches: dict[str, Entry] = {}

    def add_switch(variable: str, stored: str | None, text: str, default: str | None) -> None:
        if variable in hidden or variable in switches:
            return
        stored = stored or split_stored(variable, "FEATURE_", feature_groups)
        table = tables.get(variable) or (tables.get(stored) if stored else None) or {}
        entry = Entry(name=variable, stored=stored, source="switch")
        entry.text = comment(variable, text, table.get("text"), template[variable].text if variable in template else None)
        entry.default = defaults.get(variable, default if default not in (None, "") else table.get("default"))
        switches[variable] = entry

    for key, definition in schema.items():
        if key.startswith("FEATURE_") and not key.startswith("FEATURE_MODULES_GATE_"):
            add_switch(key, stored_row(key, definition), definition.get("description", ""), definition.get("default"))
    for module, label in read_modules(app).items():
        gate = f"FEATURE_MODULES_GATE_{module.upper()}"
        if gate not in schema:
            continue  # a module without API routes of its own: nothing to gate
        text = MODULE_GATE.format(label=data.get("module_names", {}).get(module, label))
        add_switch(gate, f"MODULES.GATE_{module.upper()}", text, schema[gate].get("default"))
    for variable in chart["features"]:
        if variable.startswith("FEATURE_"):
            add_switch(variable, None, "", None)
    for key in list(tables) + list(template) + list(notes):
        if re.fullmatch(r"FEATURE_[A-Z0-9_]+", key) and not key.endswith("_") and not key.startswith("FEATURE_MODULES_GATE_"):
            add_switch(key, None, "", None)

    # -- settings: CONFIG_* -------------------------------------------------
    settings: dict[str, Entry] = {}
    excluded_upper = {key.upper() for key in excluded} | {key.upper() for key in named}

    def add_setting(stored: str, text: str, default: str | None, secret: bool = False, options: list[str] | None = None) -> None:
        group = stored.split(".", 1)[0]
        variable = variable_for("CONFIG_", stored)
        if group not in groups or stored.upper() in excluded_upper or variable in hidden or stored in hidden:
            return
        if variable_for("FEATURE_", stored) in switches or variable in settings:
            return
        table = tables.get(stored) or tables.get(variable) or {}
        entry = Entry(name=variable, stored=stored, source="setting", secret=secret, options=options or [])
        entry.text = comment(variable, text, table.get("text"))
        entry.default = defaults.get(variable, default if default not in (None, "") else table.get("default"))
        settings[variable] = entry

    for key, definition in schema.items():
        if (stored := stored_row(key, definition)) and not key.startswith("FEATURE_"):
            add_setting(
                stored,
                definition.get("description", ""),
                definition.get("default"),
                bool(definition.get("sensitive")),
                [str(option.get("value", option)) if isinstance(option, dict) else str(option) for option in definition.get("options", [])],
            )
    for key in tables:
        if "." in key:
            add_setting(key, "", None)
        elif key.startswith("CONFIG_") and (stored := split_stored(key, "CONFIG_", groups)):
            add_setting(stored, "", None)
    for key in notes:
        if key.startswith("CONFIG_") and (stored := split_stored(key, "CONFIG_", groups)):
            add_setting(stored, "", None)
    for stored in sorted(read_stored_pairs(app, groups)):
        add_setting(stored, "", None)

    # -- every other name ---------------------------------------------------
    plain: dict[str, Entry] = {}
    for name in dict.fromkeys([*template, *schema, *read, *chart_values, *[k for k in tables if "." not in k]]):
        if name.startswith(("FEATURE_", "CONFIG_")) or name in hidden or name in internal:
            continue
        if any(name in names for names in containers.values()) and name not in template and name not in read:
            continue
        known = name in template or name in schema or name in read or name in chart_values
        if not known:
            continue  # a docs table names many things that are not variables
        definition = schema.get(name)
        if definition and stored_row(name, definition) and name not in template and name not in read:
            continue  # a stored setting: listed under CONFIG_*
        entry = template.get(name) or Entry(name=name, source="code")
        table = tables.get(name, {})
        described = definition.get("description") if definition else None
        shared = entry.block is not None and sum(1 for other in template.values() if other.block == entry.block and other.section == entry.section) > 1
        title_only = (entry.text or "").strip().rstrip(".") == (entry.section or "").strip().rstrip(".")
        if name in chart_values or shared or title_only:
            # The settings page's one line speaks of this variable alone; a block of the env template speaks of several.
            entry.text = comment(name, described, definitions.get(name), entry.text, table.get("text"))
        else:
            entry.text = comment(name, entry.text, described, table.get("text"))
        if name in defaults:
            entry.default = defaults[name]
        elif entry.default is None:
            entry.default = (definition or {}).get("default") or read.get(name) or table.get("default")
        entry.secret = is_secret(name, definition)
        if not entry.section:
            entry.section = "Not in the env template"
        plain[name] = entry

    missing = sorted(e.name for e in [*switches.values(), *settings.values(), *plain.values()] if not e.text)
    unplaced = sorted(chart["emitted"] - set(plain) - set(switches) - set(settings) - internal - {n for names in containers.values() for n in names})
    # A variable the chart sets for the application has to name the value that sets it: under `env` it would fight the chart.
    unnamed = sorted(n for n in chart["emitted"] if n in plain and n not in chart_values)
    stale = sorted(n for n in chart_values if n not in chart["emitted"] and n not in data.get("chart_passthrough", {}).get("names", []))
    return {
        "plain": plain,
        "switches": switches,
        "settings": settings,
        "sections": sections,
        "chart": chart,
        "chart_values": chart_values,
        "chart_topics": chart_topics,
        "internal": internal_topics,
        "containers": containers,
        "named": named,
        "not_settings": not_settings,
        "groups": groups,
        "excluded": excluded,
        "missing": missing,
        "unplaced": unplaced,
        "unnamed": unnamed,
        "stale": stale,
        "reference": app_reference(app),
    }


# --------------------------------------------------------------------------
# Markdown
# --------------------------------------------------------------------------


def default_cell(entry: Entry) -> str:
    if entry.secret:
        return "secret"
    value = entry.default
    if value is None or value.strip() in {"", "—", "–", "-"}:
        return "unset" if entry.source == "template" else ("empty" if value == "" else "–")
    value = re.sub(r"[¹²³⁴⁵]+$", "", value.strip()).strip()  # a footnote mark of the source table
    if re.search(r"your_|changeme|_here\b", value, re.I):
        return "a placeholder"
    if value.startswith("unset; example "):
        return "unset; example " + code(value[len("unset; example ") :])
    if re.search(r"[`*]", value) or (" " in value and not value.startswith(("{", "[", '"'))):
        # Already Markdown, or a phrase: keep the words, drop the emphasis.
        return flatten(re.sub(r"\*+([^*]+)\*+", r"\1", value))
    return code(flatten(value))


def switch_default(entry: Entry) -> str:
    """A switch is stored as 1, 0, on or off in places; the variable takes true or false."""
    word = {"1": "true", "on": "true", "0": "false", "off": "false"}.get((entry.default or "").strip(" `*").lower())
    return code(word) if word else default_cell(entry)


def table(head: list[str], rows: list[list[str]]) -> list[str]:
    out = ["| " + " | ".join(head) + " |", "| " + " | ".join("---" for _ in head) + " |"]
    out += ["| " + " | ".join(row) + " |" for row in rows]
    return out + [""]


def render(result: dict, data: dict) -> str:
    plain: dict[str, Entry] = result["plain"]
    switches: dict[str, Entry] = result["switches"]
    settings: dict[str, Entry] = result["settings"]
    chart = result["chart"]
    chart_values: dict[str, str] = result["chart_values"]
    internal: dict[str, dict[str, str]] = result["internal"]
    containers: dict[str, dict[str, str]] = result["containers"]
    named_values = [name for name in chart_values if name in plain]
    through_env = [name for name in plain if name not in chart_values]
    internal_names = {name for names in internal.values() for name in names}
    container_names = {name for names in containers.values() for name in names}
    # A name two containers read (SYNAPLAN_URL) is one name.
    total = len({*plain, *switches, *settings, *internal_names, *container_names})
    base = chart["base"]

    out: list[str] = []
    add = out.append
    add("# Environment variables")
    add("")
    add("<!-- Generated by scripts/environment-reference.py. Do not edit by hand: change the application's sources or scripts/environment-reference.toml and run the script again. -->")
    add("")
    add(f"Every environment variable of a Synaplan installation: {total} names, each with what it does and the chart value that sets it.")
    add(f"Read from metadist/synaplan: {result['reference']}.")
    add("A variable the image you run does not know yet is ignored by it. Where the chart knows the release that first reads a variable, the render fails below that release.")
    add("")
    out.extend(table(
        ["Part", "Variables", "Set with"],
        [
            ["[1. Variables with a chart value of their own](#1-variables-with-a-chart-value-of-their-own)", str(len(named_values)), "the named value"],
            ["[2. Feature switches](#2-feature-switches-feature_)", str(len(switches)), "`features.*` or `featurePins`"],
            ["[3. Admin settings](#3-admin-settings-config_)", str(len(settings)), "`settings` or `settingSecrets`"],
            ["[4. Everything else](#4-everything-else-through-env)", str(len(through_env)), "`env`"],
            ["[5. Names to leave alone](#5-names-to-leave-alone)", str(len(internal_names)), "nothing"],
            ["[6. The chart's other containers](#6-the-charts-other-containers)", str(len(container_names)), "the named value"],
        ],
    ))
    add("## How a variable reaches the pods")
    add("")
    add("The web, worker, scheduler and pump pods run the same image and get the same variables. Four values of the `synaplan` chart fill them:")
    add("")
    add("- **A named value** (`database.host`, `oidc.clientId`, `signup.ipLimit`). The chart owns the variable: set the value, not the variable. For most of these names a second entry under `env` fails the render.")
    add("- **`features.<key>`** for the common on/off switches, and **`featurePins.\"GROUP.SETTING\"`** for any other switch. Both emit `FEATURE_<GROUP>_<SETTING>` with `true` or `false`.")
    add(f"- **`settings.\"GROUP.SETTING\"`** for a setting the application stores in its database. It emits `CONFIG_<GROUP>_<SETTING>` and needs Synaplan {base} or newer. **`settingSecrets`** is the same map with the value read from a Secret.")
    add("- **`env`**, a list of `name` and `value`, for everything else. `env` replaces the chart's default list, so keep `APP_ENV` and `APP_DEBUG` in it.")
    add("")
    add("The environment wins over the value stored in the database, and the stored value wins over the built-in default. A field the environment sets shows as locked in the admin pages and names its variable. An empty variable sets nothing.")
    add("")
    add("A password, key or token does not belong in a values file. Where the chart has a `…SecretRef` value, use it. Under `env`, reference a Secret:")
    add("")
    add("```yaml")
    add("env:")
    add("  - name: APP_ENV")
    add("    value: prod")
    add("  - name: APP_DEBUG")
    add('    value: "false"')
    add("  - name: STRIPE_SECRET_KEY")
    add("    valueFrom:")
    add("      secretKeyRef:")
    add("        name: synaplan-stripe")
    add("        key: secret-key")
    add("```")
    add("")
    add("In the tables, **secret** in the default column marks such a variable.")
    add("")

    # 1 ---------------------------------------------------------------------
    add("## 1. Variables with a chart value of their own")
    add("")
    add("Set the value in the second column. Do not repeat the variable under `env`. A provider key is the one exception: a key you put under `env`, from a Secret of your own, takes the place of the chart's entry.")
    add("")
    for topic, names in result["chart_topics"].items():
        rows = [[code(name), flatten(chart_values[name]), flatten(plain[name].text)] for name in names if name in plain]
        if not rows:
            continue
        add(f"### {topic}")
        add("")
        out.extend(table(["Variable", "Chart value", "What it does"], rows))

    # 2 ---------------------------------------------------------------------
    add("## 2. Feature switches (`FEATURE_*`)")
    add("")
    add("`true` switches the feature on for the whole installation, `false` switches it off, and an unset variable leaves the stored switch. A value that is not a boolean is ignored. The switch wins over a person's own setting and over a group policy.")
    add("")
    gates = ", ".join(f"`{group}` from {release}" for group, release in sorted(chart["pin_since"].items()))
    add(f"`featurePins` needs Synaplan 5.0.0 or newer. Two groups are read from a later release, and the render fails below it: {gates}.")
    add("")
    rows = []
    for name in sorted(switches):
        entry = switches[name]
        if name in chart["features"]:
            where = f"`features.{chart['features'][name]}`"
        elif entry.stored:
            where = f'`featurePins."{entry.stored}"`'
        else:
            where = "`env`"
        rows.append([code(name), where, switch_default(entry), flatten(entry.text)])
    out.extend(table(["Variable", "Chart value", "Default", "What it does"], rows))
    add("A module gate (`FEATURE_MODULES_GATE_<ID>`) does not switch a module off. It decides what the routes of a module answer that is not set up; a module that is set up is never gated. Only a module with API routes of its own has a gate. The table names the gates of the release above; a module added later follows the same rule.")
    add("")

    # 3 ---------------------------------------------------------------------
    add("## 3. Admin settings (`CONFIG_*`)")
    add("")
    add(f"A setting the application stores in its database, under a group and a name. `settings.\"GROUP.SETTING\"` emits `CONFIG_<GROUP>_<SETTING>`; Synaplan {base} and newer read it. `true` and `false` are sent as those words, a map or a list as JSON.")
    add("")
    add("The table lists the settings the application names in its settings page, its docs and its code. A group can hold more: any setting of a listed group follows the same rule, and a group that is not listed here is not read from `CONFIG_*`.")
    add("")
    refused = ", ".join(f"`{key}`" for key in result["excluded"] if key.upper() not in {k.upper() for k in result["named"]})
    add(f"Not settable this way: {refused} (stored encrypted, or bookkeeping), and the switches that have a variable of their own:")
    add("")
    out.extend(table(["Stored switch", "Set it with"], [[code(key), flatten(where)] for key, where in result["named"].items()]))
    add("The application also keeps a few values under these groups that are not settings. A variable for one of them would break what it tracks:")
    add("")
    out.extend(table(["Stored value", "What it is"], [[code(key), flatten(text)] for key, text in result["not_settings"].items()]))
    by_group: dict[str, list[Entry]] = {}
    for entry in settings.values():
        by_group.setdefault(entry.stored.split(".", 1)[0], []).append(entry)
    for group in sorted(result["groups"]):
        entries = sorted(by_group.get(group, []), key=lambda e: e.name)
        since = chart["since"].get(group)
        add(f"### `{group}`" + (f" (Synaplan {since} or newer)" if since else ""))
        add("")
        if text := data.get("groups", {}).get(group):
            add(text)
            add("")
        if not entries:
            if not data.get("groups", {}).get(group):
                add("This group holds on/off switches only. They are in part 2.")
                add("")
            continue
        rows = []
        for entry in entries:
            where = f'`settingSecrets."{entry.stored}"`' if entry.secret else f'`settings."{entry.stored}"`'
            text = entry.text
            if entry.options:
                text += " One of: " + ", ".join(f"`{option}`" for option in entry.options) + "."
            rows.append([code(entry.name), where, default_cell(entry), flatten(text)])
        out.extend(table(["Variable", "Chart value", "Default", "What it does"], rows))

    # 4 ---------------------------------------------------------------------
    add("## 4. Everything else, through `env`")
    add("")
    add("Variables without a chart value of their own, in the order of the application's `backend/.env.example`. The middle column shows the value in that template, which is the value of a local development stack; **unset** means the template leaves the line commented out and the application's own default applies. Variables that share one comment share one row.")
    add("")
    order = [*result["sections"], "Not in the env template"]
    by_section: dict[str, list[Entry]] = {}
    for name in through_env:
        by_section.setdefault(plain[name].section, []).append(plain[name])
    for section in order:
        entries = by_section.get(section)
        if not entries:
            continue
        add(f"### {section}")
        add("")
        rows = []
        merged: dict[tuple, list[Entry]] = {}
        for entry in entries:
            key = (entry.block, entry.text) if entry.block is not None else (entry.name, entry.text)
            merged.setdefault(key, []).append(entry)
        for group_entries in merged.values():
            names = "<br>".join(code(entry.name) for entry in group_entries)
            values = "<br>".join(default_cell(entry) for entry in group_entries)
            rows.append([names, values, flatten(group_entries[0].text)])
        # A name the template does not carry has no template value: the column holds the default of the code.
        out.extend(table(["Variable", "In the template" if section in result["sections"] else "Default", "What it does"], rows))

    # 5 ---------------------------------------------------------------------
    add("## 5. Names to leave alone")
    add("")
    add("The application or its start scripts read these, and an operator does not set them: the chart, Kubernetes, the web server or the image sets them, or they exist for development and tests. They are listed so that a name you meet in a pod or in the code has an explanation. Do not put them under `env`.")
    add("")
    for heading, names in internal.items():
        add(f"### {heading}")
        add("")
        out.extend(table(["Variable", "What it is for"], [[code(name), flatten(text)] for name, text in names.items()]))

    # 6 ---------------------------------------------------------------------
    add("## 6. The chart's other containers")
    add("")
    add("Variables of the containers the `synaplan` chart starts beside the application. The application does not read them.")
    add("")
    for container, names in containers.items():
        add(f"### {container}")
        add("")
        out.extend(table(["Variable", "Chart value, and what it is for"], [[code(name), flatten(text)] for name, text in names.items()]))
    return "\n".join(out).rstrip("\n") + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--app", required=True, type=Path, help="a checkout of metadist/synaplan")
    parser.add_argument("--check", action="store_true", help="fail when docs/environment-variables.md is not up to date")
    arguments = parser.parse_args()
    app = arguments.app.resolve()
    if not (app / "backend" / ".env.example").is_file():
        fail(f"{app} is not a checkout of metadist/synaplan")
    data = tomllib.loads(DATA.read_text(encoding="utf-8"))
    result = build(app, data)
    problems = []
    if result["missing"]:
        problems.append("no comment for: " + ", ".join(result["missing"]) + f"\n  add one under [notes] in {DATA.name}, or list the name under [hidden]")
    if result["unplaced"]:
        problems.append("the chart sets these, and the list does not place them: " + ", ".join(result["unplaced"]) + f"\n  add them under [chart.*], [internal] or [containers.*] in {DATA.name}")
    if result["unnamed"]:
        problems.append("the chart sets these for the application, and no chart value is named for them: " + ", ".join(result["unnamed"]) + f"\n  add them under [chart.*] or [internal.*] in {DATA.name}")
    if result["stale"]:
        problems.append("listed under [chart.*], and the chart does not set them: " + ", ".join(result["stale"]))
    if problems:
        fail("\n" + "\n".join(problems))
    text = render(result, data)
    if arguments.check:
        if not OUT.is_file() or OUT.read_text(encoding="utf-8") != text:
            fail(f"{OUT.relative_to(REPO)} is out of date. Run this script without --check.")
        return
    OUT.write_text(text, encoding="utf-8")
    counts = {key: len(result[key]) for key in ("plain", "switches", "settings")}
    counts["internal"] = sum(len(names) for names in result["internal"].values())
    counts["containers"] = sum(len(names) for names in result["containers"].values())
    print(f"wrote {OUT.relative_to(REPO)}: {counts}")


if __name__ == "__main__":
    main()
