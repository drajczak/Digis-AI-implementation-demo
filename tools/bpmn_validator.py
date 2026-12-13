"""Deep BPMN 2.0 (ISO/IEC 19510) & BPMNDI structural validator."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from pathlib import Path

BPMN_NS_URI = "http://www.omg.org/spec/BPMN/20100524/MODEL"
BPMNDI_NS_URI = "http://www.omg.org/spec/BPMN/20100524/DI"
NS = {"bpmn": BPMN_NS_URI, "bpmndi": BPMNDI_NS_URI}

FLOW_NODE_TAGS = (
    "startEvent",
    "endEvent",
    "intermediateCatchEvent",
    "intermediateThrowEvent",
    "task",
    "userTask",
    "serviceTask",
    "scriptTask",
    "businessRuleTask",
    "sendTask",
    "receiveTask",
    "manualTask",
    "subProcess",
    "callActivity",
    "exclusiveGateway",
    "parallelGateway",
    "inclusiveGateway",
    "eventBasedGateway",
)

EVENT_DEFINITION_TAGS = (
    "timerEventDefinition",
    "errorEventDefinition",
    "escalationEventDefinition",
    "messageEventDefinition",
    "signalEventDefinition",
    "conditionalEventDefinition",
    "compensateEventDefinition",
    "terminateEventDefinition",
)

HUMAN_KEYWORDS = (
    "human",
    "człowiek",
    "operator",
    "owner",
    "handlowiec",
    "dyrektor",
    "manager",
    "approver",
    "reviewer",
    "sales",
    "rep",
    "ops",
    "specjalista",
)


def _local_tag(elem: ET.Element) -> str:
    return elem.tag.split("}", 1)[-1] if "}" in elem.tag else elem.tag


def _inspect_bpmndi(root: ET.Element, file_name: str, flow_node_ids: set[str]) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []
    diagrams = root.findall(".//bpmndi:BPMNDiagram", NS)
    shapes = root.findall(".//bpmndi:BPMNShape", NS)
    edges = root.findall(".//bpmndi:BPMNEdge", NS)

    if not diagrams:
        errors.append(
            f"{file_name}: missing <bpmndi:BPMNDiagram> (BPMNDI layout required for rendering in Camunda/draw.io)."
        )
        return errors, warnings

    if not shapes:
        errors.append(f"{file_name}: <bpmndi:BPMNDiagram> contains no <bpmndi:BPMNShape> bounds.")
        return errors, warnings

    shaped_ids = {s.attrib.get("bpmnElement", "") for s in shapes}
    missing_shapes = sorted(flow_node_ids - shaped_ids)
    if missing_shapes:
        errors.append(
            f"{file_name}: <bpmndi:BPMNDiagram> is missing <bpmndi:BPMNShape> for flow nodes: {missing_shapes}."
        )
    if not edges:
        warnings.append(f"{file_name}: <bpmndi:BPMNDiagram> contains no <bpmndi:BPMNEdge> waypoints.")
    return errors, warnings


def _inspect_process(proc: ET.Element, file_name: str, all_node_to_proc: dict[str, str]) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []
    proc_id = proc.attrib.get("id", "<unnamed_process>")

    local_nodes: dict[str, ET.Element] = {}
    for tag in (*FLOW_NODE_TAGS, "boundaryEvent"):
        for node in proc.findall(f".//bpmn:{tag}", NS):
            nid = node.attrib.get("id", "")
            if nid:
                local_nodes[nid] = node

    # Validate lanes and flowNodeRef references
    lanes = proc.findall(".//bpmn:lane", NS)
    referenced_in_lanes: set[str] = set()
    for lane in lanes:
        lane_id = lane.attrib.get("id", "<lane>")
        for ref in lane.findall("bpmn:flowNodeRef", NS):
            ref_id = (ref.text or "").strip()
            if not ref_id or ref_id not in local_nodes:
                errors.append(
                    f"{file_name} ({proc_id}): lane '{lane_id}' references unknown flowNodeRef '{ref_id}'."
                )
            else:
                referenced_in_lanes.add(ref_id)

    # Validate sequenceFlows stay strictly within this process (no cross-pool sequenceFlow!)
    incoming_count: dict[str, int] = {nid: 0 for nid in local_nodes}
    outgoing_flows: dict[str, list[ET.Element]] = {nid: [] for nid in local_nodes}

    for seq in proc.findall(".//bpmn:sequenceFlow", NS):
        fid = seq.attrib.get("id", "<sequenceFlow>")
        src = seq.attrib.get("sourceRef", "")
        tgt = seq.attrib.get("targetRef", "")

        if src not in local_nodes:
            other_proc = all_node_to_proc.get(src)
            reason = f"crosses pool from '{other_proc}'" if other_proc else "unknown sourceRef"
            errors.append(f"{file_name} ({proc_id}): sequenceFlow '{fid}' {reason} ('{src}' -> '{tgt}').")
        else:
            outgoing_flows[src].append(seq)

        if tgt not in local_nodes:
            other_proc = all_node_to_proc.get(tgt)
            reason = f"crosses pool into '{other_proc}' (use messageFlow!)" if other_proc else "unknown targetRef"
            errors.append(f"{file_name} ({proc_id}): sequenceFlow '{fid}' {reason} ('{src}' -> '{tgt}').")
        else:
            incoming_count[tgt] = incoming_count.get(tgt, 0) + 1

    # Validate boundaryEvents (must attach to local activity AND carry typed EventDefinition)
    for b_evt in proc.findall(".//bpmn:boundaryEvent", NS):
        bid = b_evt.attrib.get("id", "<boundaryEvent>")
        attached = b_evt.attrib.get("attachedToRef", "")
        if not attached or attached not in local_nodes:
            errors.append(
                f"{file_name} ({proc_id}): boundaryEvent '{bid}' has missing/invalid attachedToRef '{attached}'."
            )
        has_typed_def = any(
            b_evt.find(f"bpmn:{ed_tag}", NS) is not None for ed_tag in EVENT_DEFINITION_TAGS
        )
        if not has_typed_def:
            errors.append(
                f"{file_name} ({proc_id}): boundaryEvent '{bid}' lacks a typed EventDefinition "
                "(timerEventDefinition / errorEventDefinition / escalationEventDefinition)."
            )
        if not outgoing_flows.get(bid):
            errors.append(f"{file_name} ({proc_id}): boundaryEvent '{bid}' has no outgoing exception sequenceFlow.")

    # Check orphaned nodes and unlabeled diverging XOR gateways
    for nid, node in local_nodes.items():
        ntype = _local_tag(node)
        if ntype == "boundaryEvent":
            continue
        inc = incoming_count.get(nid, 0)
        outs = outgoing_flows.get(nid, [])
        if ntype == "startEvent" and not outs:
            errors.append(f"{file_name} ({proc_id}): startEvent '{nid}' has no outgoing sequenceFlow.")
        elif ntype == "endEvent" and inc == 0:
            errors.append(f"{file_name} ({proc_id}): endEvent '{nid}' has no incoming sequenceFlow.")
        elif ntype not in ("startEvent", "endEvent") and (inc == 0 or not outs):
            warnings.append(
                f"{file_name} ({proc_id}): flow node '{nid}' ({ntype}) is disconnected (in={inc}, out={len(outs)})."
            )

        if ntype == "exclusiveGateway" and len(outs) > 1:
            unlabeled = [
                f.attrib.get("id", "<flow>")
                for f in outs
                if not (f.attrib.get("name", "").strip())
                and f.find("bpmn:conditionExpression", NS) is None
            ]
            if unlabeled:
                warnings.append(
                    f"{file_name} ({proc_id}): diverging exclusiveGateway '{nid}' has unlabeled outgoing branches: {unlabeled}."
                )

    return errors, warnings


def inspect_bpmn(path: Path, is_to_be: bool = False) -> dict:
    """Parse a BPMN 2.0 XML file and return structural counts, errors, and warnings."""
    if not path.exists():
        return {
            "exists": False,
            "valid_xml": False,
            "errors": [f"Missing BPMN file: {path}"],
            "warnings": [],
            "counts": {},
        }

    try:
        tree = ET.parse(path)
        root = tree.getroot()
    except ET.ParseError as exc:
        return {
            "exists": True,
            "valid_xml": False,
            "errors": [f"Invalid XML in {path.name}: {exc}"],
            "warnings": [],
            "counts": {},
        }

    counted_tags = (
        "participant",
        "process",
        "lane",
        "startEvent",
        "endEvent",
        "userTask",
        "serviceTask",
        "exclusiveGateway",
        "boundaryEvent",
        "sequenceFlow",
        "messageFlow",
    )
    counts = {tag: len(root.findall(f".//bpmn:{tag}", NS)) for tag in counted_tags}
    errors: list[str] = []
    warnings: list[str] = []

    if counts["process"] == 0:
        errors.append(f"{path.name}: no <bpmn:process> element found.")
    if counts["startEvent"] == 0:
        errors.append(f"{path.name}: no <bpmn:startEvent> found.")
    if counts["endEvent"] == 0:
        errors.append(f"{path.name}: no <bpmn:endEvent> found.")
    if counts["lane"] == 0:
        errors.append(f"{path.name}: no <bpmn:lane> found (roles/systems must be separated into lanes).")

    flow_node_ids = {
        n.attrib.get("id", "")
        for tag in (*FLOW_NODE_TAGS, "boundaryEvent")
        for n in root.findall(f".//bpmn:{tag}", NS)
        if n.attrib.get("id")
    }
    di_errors, di_warnings = _inspect_bpmndi(root, path.name, flow_node_ids)
    errors.extend(di_errors)
    warnings.extend(di_warnings)

    processes = root.findall(".//bpmn:process", NS)
    all_node_to_proc: dict[str, str] = {}
    for proc in processes:
        pid = proc.attrib.get("id", "<process>")
        for elem in proc.iter():
            eid = elem.attrib.get("id")
            if eid and eid != pid:
                all_node_to_proc[eid] = pid

    for proc in processes:
        p_err, p_warn = _inspect_process(proc, path.name, all_node_to_proc)
        errors.extend(p_err)
        warnings.extend(p_warn)

    # Validate messageFlows connect distinct pools/participants
    participant_ids = {p.attrib.get("id", "") for p in root.findall(".//bpmn:participant", NS)}
    valid_msg_endpoints = set(all_node_to_proc.keys()) | participant_ids
    for mf in root.findall(".//bpmn:messageFlow", NS):
        mf_id = mf.attrib.get("id", "<messageFlow>")
        src = mf.attrib.get("sourceRef", "")
        tgt = mf.attrib.get("targetRef", "")
        if src not in valid_msg_endpoints or tgt not in valid_msg_endpoints:
            errors.append(f"{path.name}: messageFlow '{mf_id}' has unknown endpoint ('{src}' -> '{tgt}').")
        elif src in all_node_to_proc and tgt in all_node_to_proc and all_node_to_proc[src] == all_node_to_proc[tgt]:
            errors.append(
                f"{path.name}: messageFlow '{mf_id}' connects nodes inside the SAME pool '{all_node_to_proc[src]}' (use sequenceFlow)."
            )

    # Warn if TO-BE lumps multiple userTasks (e.g. Operator + Escalation Approver) into a single human lane
    if is_to_be and counts["userTask"] >= 2:
        lanes = root.findall(".//bpmn:lane", NS)
        human_lanes = [
            ln
            for ln in lanes
            if any(k in (ln.attrib.get("name", "").lower()) for k in HUMAN_KEYWORDS)
            and "agent" not in ln.attrib.get("name", "").lower()
        ]
        if len(human_lanes) <= 1:
            warnings.append(
                f"{path.name}: {counts['userTask']} userTasks share <=1 human lane; verify whether Operator and "
                "Escalation/Director roles should occupy distinct lanes."
            )

    return {
        "exists": True,
        "valid_xml": True,
        "errors": errors,
        "warnings": warnings,
        "counts": counts,
    }
