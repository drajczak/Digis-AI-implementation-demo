"""Tier-3 n8n workflow JSON linter and Blueprint repository / Markdown cross-checker."""

from __future__ import annotations

import json
import re
from pathlib import Path

WEBHOOK_ROOT_KEYS = {"body", "headers", "params", "query", "webhookUrl", "executionMode"}
APPROVAL_NAME_HINTS = ("hitl", "approve", "approval", "akceptac", "zatwierd", "gate", "bramka", "director", "dyrektor")
VALIDATE_NAME_HINTS = ("validate", "waliduj", "walidacja", "verify", "weryfikuj")
MESSAGING_NODE_TYPES = (
    "n8n-nodes-base.gmail",
    "n8n-nodes-base.emailSend",
    "n8n-nodes-base.slack",
    "n8n-nodes-base.microsoftOutlook",
    "n8n-nodes-base.telegram",
)
LOOKUP_NODE_TYPES = (
    "n8n-nodes-base.googleSheets",
    "n8n-nodes-base.postgres",
    "n8n-nodes-base.mySql",
    "n8n-nodes-base.airtable",
)
MD_LINK_RE = re.compile(r"!?\[[^\]]*\]\(([^)]+)\)")
JSON_FIELD_RE = re.compile(r"\$json\.([A-Za-z_][A-Za-z0-9_]*)")
SVG_WIDTH_RE = re.compile(r'\bwidth=["\'](\d+(?:\.\d+)?)(?:px)?["\']')


def is_n8n_workflow_json(data: object) -> bool:
    """Return True if parsed JSON looks like an n8n workflow export."""
    return (
        isinstance(data, dict)
        and isinstance(data.get("nodes"), list)
        and isinstance(data.get("connections"), dict)
    )


def _build_connection_maps(connections: dict) -> tuple[dict[str, set[str]], dict[str, set[str]]]:
    outgoing: dict[str, set[str]] = {}
    incoming: dict[str, set[str]] = {}
    for src_name, port_map in connections.items():
        if not isinstance(port_map, dict):
            continue
        for branches in port_map.values():
            if not isinstance(branches, list):
                continue
            for branch in branches:
                if not isinstance(branch, list):
                    continue
                for edge in branch:
                    tgt = edge.get("node") if isinstance(edge, dict) else None
                    if isinstance(tgt, str):
                        outgoing.setdefault(src_name, set()).add(tgt)
                        incoming.setdefault(tgt, set()).add(src_name)
    return outgoing, incoming


def _check_if_node(node: dict, file_name: str) -> list[str]:
    errors: list[str] = []
    name = node.get("name", "<IF>")
    tv = float(node.get("typeVersion", 1))
    conds = (node.get("parameters") or {}).get("conditions") or {}
    if not isinstance(conds, dict):
        return errors
    has_v1_keys = any(k in conds for k in ("string", "number", "boolean", "dateTime"))
    has_v2_list = isinstance(conds.get("conditions"), list)
    if tv >= 2 and has_v1_keys and not has_v2_list:
        errors.append(
            f"{file_name}: IF node '{name}' has typeVersion={tv} but uses v1 conditions syntax (string/number/boolean)."
        )
    elif tv < 2 and has_v2_list and not has_v1_keys:
        errors.append(f"{file_name}: IF node '{name}' has typeVersion={tv} but uses v2 conditions.conditions array.")
    return errors


def _check_sticky_overlaps(stickies: list[dict], file_name: str) -> list[str]:
    warnings: list[str] = []
    boxes: list[tuple[str, float, float, float, float]] = []
    for st in stickies:
        pos = st.get("position") or [0, 0]
        if not isinstance(pos, list) or len(pos) < 2:
            continue
        params = st.get("parameters") or {}
        x, y = float(pos[0]), float(pos[1])
        w = float(params.get("width", 240))
        h = float(params.get("height", 160))
        boxes.append((st.get("name", "<Sticky>"), x, y, x + w, y + h))

    for idx, (n1, x1, y1, r1, b1) in enumerate(boxes):
        for n2, x2, y2, r2, b2 in boxes[idx + 1 :]:
            overlap_w = min(r1, r2) - max(x1, x2)
            overlap_h = min(b1, b2) - max(y1, y2)
            if overlap_w > 20 and overlap_h > 20:
                warnings.append(
                    f"{file_name}: Sticky notes '{n1}' and '{n2}' overlap on canvas ({int(overlap_w)}x{int(overlap_h)}px)."
                )
    return warnings


def inspect_n8n_workflow(path: Path) -> dict:
    """Inspect an n8n workflow JSON file for logical, security, and canvas traps."""
    if not path.exists():
        return {"errors": [f"Missing n8n file: {path}"], "warnings": []}

    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        return {"errors": [f"Invalid JSON in {path.name}: {exc}"], "warnings": []}

    if not is_n8n_workflow_json(data):
        return {"errors": [f"{path.name}: JSON is not a valid n8n workflow (missing nodes/connections)."], "warnings": []}

    errors: list[str] = []
    warnings: list[str] = []
    nodes: list[dict] = [n for n in data["nodes"] if isinstance(n, dict)]
    node_by_name = {n.get("name", ""): n for n in nodes}
    outgoing, incoming = _build_connection_maps(data["connections"])
    stickies: list[dict] = []
    webhook_names: set[str] = set()

    for node in nodes:
        name = node.get("name", "<Node>")
        ntype = node.get("type", "")
        lname = name.lower()
        params = node.get("parameters") or {}

        if ntype == "n8n-nodes-base.stickyNote":
            stickies.append(node)
            continue

        if ntype == "n8n-nodes-base.if":
            errors.extend(_check_if_node(node, path.name))

        if ntype == "n8n-nodes-base.webhook":
            webhook_names.add(name)
            if incoming.get(name):
                errors.append(
                    f"{path.name}: Webhook node '{name}' is wired mid-flow (has incoming connections from {sorted(incoming[name])})."
                )
            auth = params.get("authentication", "none")
            if not auth or auth == "none":
                warnings.append(f"{path.name}: Webhook node '{name}' has authentication='none'.")

        if ntype in MESSAGING_NODE_TYPES and any(h in lname for h in APPROVAL_NAME_HINTS):
            op = params.get("operation", "send")
            if op == "send" and outgoing.get(name):
                errors.append(
                    f"{path.name}: Approval/HITL node '{name}' uses non-blocking operation='send' instead of 'sendAndWait'."
                )

        if params.get("operation", "") == "sendAndWait" and outgoing.get(name):
            targets = sorted(outgoing[name])
            has_gate = any(
                (node_by_name.get(t) or {}).get("type") in ("n8n-nodes-base.if", "n8n-nodes-base.switch")
                for t in targets
            )
            if not has_gate:
                errors.append(
                    f"{path.name}: Send-and-Wait node '{name}' connects directly to {targets} without an IF/Switch decision gate "
                    "(risk of executing write/commit on rejection or timeout)."
                )

        if node.get("onError") == "continueErrorOutput":
            main_branches = (data["connections"].get(name) or {}).get("main") or []
            if len(main_branches) < 2 or not main_branches[1]:
                errors.append(
                    f"{path.name}: Node '{name}' sets onError='continueErrorOutput' but its error branch (main[1]) is disconnected."
                )

        if ntype == "n8n-nodes-base.code":
            js_code = params.get("jsCode", "")
            if re.search(r"\bNumber\s*\(", js_code) and not re.search(
                r"===\s*null|!==\s*null|==\s*null|===\s*['\"]{2}|typeof\s+\w+\s*===?\s*['\"]number['\"]",
                js_code,
            ):
                warnings.append(
                    f"{path.name}: Code node '{name}' uses Number(...) without null/empty-string guard (Number(null) === 0)."
                )

        if any(h in lname for h in VALIDATE_NAME_HINTS) and ntype == "n8n-nodes-base.set":
            errors.append(
                f"{path.name}: Node '{name}' promises validation in its name but is a pass-through Set node."
            )

        if ntype in LOOKUP_NODE_TYPES and params.get("operation", "read") in ("read", "lookup", "get", "getAll"):
            if not node.get("alwaysOutputData", False):
                warnings.append(
                    f"{path.name}: Lookup node '{name}' lacks alwaysOutputData=true (empty result may halt execution silently)."
                )

        if ("httpRequest" in ntype or "lmChat" in ntype or "openAi" in ntype or "agent" in ntype.lower()):
            if not node.get("onError") and not node.get("continueOnFail"):
                warnings.append(
                    f"{path.name}: External/LLM node '{name}' has no onError/continueOnFail fallback configured."
                )

    # Check direct children of Webhook nodes reading $json.<field> instead of $json.body.<field>
    for wh in webhook_names:
        for child_name in outgoing.get(wh, set()):
            child = node_by_name.get(child_name)
            if not child:
                continue
            raw_params = json.dumps(child.get("parameters") or {})
            bad_fields = sorted(
                {m.group(1) for m in JSON_FIELD_RE.finditer(raw_params) if m.group(1) not in WEBHOOK_ROOT_KEYS}
            )
            if bad_fields:
                errors.append(
                    f"{path.name}: Node '{child_name}' reads $json.{bad_fields[0]} directly from Webhook '{wh}' "
                    "(webhook payload lives under $json.body.*)."
                )

    # Check direct children of LLM / Send-and-Wait nodes for $json context loss
    for node in nodes:
        src_name = node.get("name", "")
        ntype = node.get("type", "")
        op = (node.get("parameters") or {}).get("operation", "")
        if op == "sendAndWait" or "lmChat" in ntype or "openAi" in ntype or "agent" in ntype.lower():
            for child_name in outgoing.get(src_name, set()):
                child = node_by_name.get(child_name)
                if not child:
                    continue
                raw_params = json.dumps(child.get("parameters") or {})
                ctx_fields = sorted(
                    m.group(1)
                    for m in JSON_FIELD_RE.finditer(raw_params)
                    if m.group(1) not in {"approved", "decision", "output", "text", "response"}
                )
                if ctx_fields:
                    warnings.append(
                        f"{path.name}: Node '{child_name}' after LLM/HITL '{src_name}' reads $json.{ctx_fields[0]} directly; "
                        "use $('SourceNode').item.json.* to avoid context loss."
                    )

    warnings.extend(_check_sticky_overlaps(stickies, path.name))
    return {"errors": errors, "warnings": warnings}


def _check_python_file(py_path: Path) -> list[str]:
    warnings: list[str] = []
    text = py_path.read_text(encoding="utf-8", errors="replace")
    phone_m = re.search(r"(?i)phone[^\n]*re\.compile|PHONE_RE\s*=", text)
    pesel_m = re.search(r"(?i)(?:pesel|national_id)[^\n]*re\.compile|(?:PESEL|NATIONAL_ID)_RE\s*=|\\d\{11\}", text)
    if phone_m and pesel_m and phone_m.start() < pesel_m.start():
        warnings.append(
            f"{py_path.name}: phone regex appears before 11-digit PESEL/national ID regex "
            "(phone pattern may swallow PESEL and mislabel it as [PHONE])."
        )
    if re.search(r"(?i)(?:patient|name)[^\n]*\[A-Z\]\[a-z\]\+", text):
        warnings.append(
            f"{py_path.name}: name-masking regex uses ASCII-only [A-Z][a-z]+ and will miss Unicode/diacritics (e.g. 'Łukasz Wójcik')."
        )
    return warnings


def _check_markdown_file(md_path: Path, root_dir: Path) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []
    text = md_path.read_text(encoding="utf-8", errors="replace")
    lower = text.lower()

    for match in MD_LINK_RE.finditer(text):
        raw_target = match.group(1).strip().split()[0].strip("<>")
        if not raw_target or raw_target.startswith(("#", "http://", "https://", "mailto:", "file://", "data:")):
            continue
        rel_part = raw_target.split("#", 1)[0].split("?", 1)[0]
        if not rel_part:
            continue
        resolved = (md_path.parent / rel_part).resolve()
        root_resolved = (root_dir / rel_part.lstrip("/")).resolve()
        if not resolved.exists() and not root_resolved.exists():
            errors.append(f"{md_path.name}: broken relative link/embed '{raw_target}'.")

    if re.search(r"iso(?:/iec)?\s*42001\s+(?:log\s+)?(?:format|schema)", lower):
        warnings.append(
            f"{md_path.name}: describes ISO 42001 as a log format/schema (ISO/IEC 42001 is an AI Management System standard; use 'aligned with')."
        )
    if re.search(r"\b(?:no\s+pii|zero\s+pii|brak\s+pii)\b", lower):
        warnings.append(
            f"{md_path.name}: strong 'no PII' claim detected — verify masking covers names, phones, addresses, NIP, and emails."
        )
    if re.search(r"<\s*1\s*(?:month|miesi[aą]c)", lower):
        warnings.append(
            f"{md_path.name}: '< 1 month' payback claim detected — verify realistic all-in CapEx hours and capacity-vs-cash math."
        )
    if md_path.name.lower() == "readme.md" and "validate_canvas.py" in text:
        if not list(root_dir.rglob("validate_canvas.py")):
            warnings.append(
                "README.md references validate_canvas.py, but validate_canvas.py is missing from the repository."
            )
    return errors, warnings


def inspect_directory(root_dir: Path) -> dict:
    """Scan a blueprint or repo directory for Markdown link integrity, overclaims, and wide SVGs."""
    errors: list[str] = []
    warnings: list[str] = []

    for md_path in sorted(root_dir.rglob("*.md")):
        if ".git" in md_path.parts or "node_modules" in md_path.parts:
            continue
        m_err, m_warn = _check_markdown_file(md_path, root_dir)
        errors.extend(m_err)
        warnings.extend(m_warn)

    for py_path in sorted(root_dir.rglob("*.py")):
        if ".git" in py_path.parts or "venv" in py_path.parts or ".venv" in py_path.parts:
            continue
        warnings.extend(_check_python_file(py_path))

    for svg_path in sorted(root_dir.rglob("*.svg")):
        if ".git" in svg_path.parts:
            continue
        svg_head = svg_path.read_text(encoding="utf-8", errors="replace")[:2048]
        m = SVG_WIDTH_RE.search(svg_head)
        if m and float(m.group(1)) > 1400:
            warnings.append(
                f"{svg_path.name}: wide fixed SVG width ({m.group(1)}px > 1400px) — ensure README includes a click-to-enlarge link."
            )

    return {"errors": errors, "warnings": warnings}
