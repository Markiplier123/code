#!/usr/bin/env python3
"""
Merge flow+commands and rename names based on command definitions.

Rules
-----
- If a step has items[]:
    Rename ONLY each items[i].name using:
       "<xmit>_<byte>_<size_bytes>_<bit>_<size_bits><labelCamelCase>"
    xmit comes from the step itself. byte/bit come from the item.
    size_bytes/size_bits + label come from commands.logical_definitions
    matched by (xmit, byte_index, bit_index).
- If a step has NO items[]:
    Rename ONLY full_command_can.name.
    Try to find a command definition by xmit (and no byte/bit). If none,
    fall back to step.title for the label (camelCase).
- livedata_show[*].items[]:
    Use xmit from the referenced step id in `from`, then same rule as above.

Input
-----
flow_path:     JSON file (supports .txt or .json formats) with {"metadata": {...}, "flow": [...]}
commands_path: JSON file (supports .txt or .json formats) with {"logical_definitions": [...], "xmit_definitions": [...]}
Output
------
merged JSON: {"metadata": {...}, "flow": [...], "commands": {...}, "variables": [...], "Javascript": [...]} with renamed fields.
"""

from __future__ import annotations
import argparse
import json
import re
from pathlib import Path
from typing import Any, Dict, Tuple, Optional, List


# ---------- helpers ----------
def load_json(p: Path) -> Any:
    """Load JSON data from either .txt or .json files."""
    return json.loads(p.read_text(encoding="utf-8"))


def save_json(p: Path, obj: Any) -> None:
    p.write_text(json.dumps(obj, indent=2, ensure_ascii=False), encoding="utf-8")


def to_lower_camel(s: str) -> str:
    """Convert 'Number of Keys Inside Cabin' -> 'numberOfKeysInsideCabin'."""
    s = re.sub(r"[^0-9A-Za-z]+", " ", str(s)).strip()
    if not s:
        return ""
    parts = s.split()
    head = parts[0].lower()
    tail = [w.capitalize() for w in parts[1:]]
    return "".join([head] + tail)


def compose_name(
    xmit: str,
    b: Optional[int] = None,
    size_b: Optional[int] = None,
    bit: Optional[int] = None,
    size_bit: Optional[int] = None,
    label: str = "",
) -> str:
    parts = [str(xmit)]
    if b is not None:
        parts.append(str(b))
    if size_b is not None:
        parts.append(str(size_b))
    if bit is not None:
        parts.append(str(bit))
    if size_bit is not None:
        parts.append(str(size_bit))
    base = "_".join(parts)
    label_cc = to_lower_camel(label)
    return f"{base}_{label_cc}" if label_cc else base


def extract_substring_params(condition: str) -> Optional[Tuple[str, int, int]]:
    """Extract variable name and substring indices from condition.

    Example: "$CabinHeaterStatus.substring(8,10) == '03'"
    Returns: ("CabinHeaterStatus", 8, 10)
    """
    pattern = r"\$(\w+)\.substring\((\d+),(\d+)\)"
    match = re.search(pattern, condition)
    if match:
        var_name = match.group(1)
        start_idx = int(match.group(2))
        end_idx = int(match.group(3))
        return (var_name, start_idx, end_idx)
    return None


def find_command_for_substring(
    commands: Dict[str, Any], var_name: str, start_idx: int, end_idx: int, flow: list
) -> Optional[Dict[str, Any]]:
    """Find command definition that matches substring operation.

    Looks for commands with label containing "(substring X:Y)" pattern.
    """
    # Find the step that stores this variable to get its xmit
    xmit = None
    for step in flow:
        store_as = step.get("store_as", "")
        # Strip whitespace and $ prefix when checking variable names
        vars_stored = [v.strip().lstrip("$") for v in store_as.split(",")]
        if var_name in vars_stored:
            xmit = step.get("xmit")
            break

    if not xmit:
        return None

    # Look for command definition with matching xmit and substring pattern in label
    substring_pattern = f"(substring {start_idx}:{end_idx})"

    for cmd in commands.get("logical_definitions", []):
        if cmd.get("xmit") == xmit:
            label = cmd.get("label", "")
            if substring_pattern.lower() in label.lower():
                return cmd

    return None


def create_variable_from_label(label: str) -> str:
    """Convert command label to camelCase variable name.

    Example: "Heater Status (substring 8:10)" -> "heaterStatus"
    """
    # Remove substring annotation
    clean_label = re.sub(r"\s*\(substring\s+\d+:\d+\)\s*", "", label)
    # Remove any leading $ signs
    clean_label = clean_label.lstrip("$")
    return to_lower_camel(clean_label)


def find_read_step_for_variable(flow: list, var_name: str) -> Optional[Dict[str, Any]]:
    """Find the read step that stores a given variable."""
    for step in flow:
        if step.get("action") == "read":
            store_as = step.get("store_as", "")
            # Check if variable is in store_as (handle comma-separated lists)
            # Strip both whitespace and $ prefix for comparison
            vars_stored = [v.strip().lstrip("$") for v in store_as.split(",")]
            if var_name in vars_stored:
                return step
    return None


def replace_substring_conditions(
    flow: list, commands: Dict[str, Any]
) -> Tuple[list, list]:
    """Replace substring conditions with cleaner variable names.

    Updates the store_as in read steps to include the new derived variables,
    and adds corresponding items for each substring-derived variable.

    Returns:
        Tuple of (updated_flow, new_variables)
    """
    new_variables = []
    substring_mappings = {}  # Map (var_name, start, end) -> new_var_name

    # First pass: Find all substring operations and create variable names
    for step in flow:
        if step.get("action") != "branch":
            continue

        condition = step.get("condition", "")
        if ".substring(" not in condition:
            continue

        # Extract all substring operations in the condition
        pattern = r"\$(\w+)\.substring\((\d+),(\d+)\)"
        matches = list(re.finditer(pattern, condition))

        if not matches:
            continue

        # Replace each substring operation
        new_condition = condition
        for match in matches:
            var_name = match.group(1)
            start_idx = int(match.group(2))
            end_idx = int(match.group(3))

            # Skip if already processed
            mapping_key = (var_name, start_idx, end_idx)
            if mapping_key in substring_mappings:
                new_var = substring_mappings[mapping_key]
                old_pattern = re.escape(f"${var_name}.substring({start_idx},{end_idx})")
                new_condition = re.sub(old_pattern, f"${new_var}", new_condition)
                continue

            # Find matching command definition
            cmd = find_command_for_substring(
                commands, var_name, start_idx, end_idx, flow
            )
            if not cmd:
                continue

            # Create new variable name from label
            new_var = create_variable_from_label(cmd.get("label", ""))
            if not new_var:
                continue

            # Store mapping
            substring_mappings[mapping_key] = new_var

            # Replace this substring occurrence in the condition
            old_pattern = re.escape(f"${var_name}.substring({start_idx},{end_idx})")
            new_condition = re.sub(old_pattern, f"${new_var}", new_condition)

            # Add to variables list
            new_var_def = {"name_var": new_var, "type": "String"}
            new_variables.append(new_var_def)

        # Update the condition
        step["condition"] = new_condition

    # Second pass: Update read steps to include new variables in store_as and items
    for (var_name, start_idx, end_idx), new_var in substring_mappings.items():
        read_step = find_read_step_for_variable(flow, var_name)
        if not read_step:
            continue

        # Add new variable to store_as
        store_as = read_step.get("store_as", "")
        if store_as and new_var not in store_as:
            # Insert new variable after the parent variable
            vars_list = [v.strip() for v in store_as.split(",")]

            # Find parent variable (with or without $ prefix)
            parent_idx = -1
            for i, v in enumerate(vars_list):
                if v.lstrip("$") == var_name:
                    parent_idx = i
                    break

            if parent_idx >= 0:
                # Always add $ prefix to the new variable in store_as
                new_var_with_prefix = f"${new_var}"
                vars_list.insert(parent_idx + 1, new_var_with_prefix)
                read_step["store_as"] = ",".join(vars_list)

        # Find the command definition for this substring
        cmd = find_command_for_substring(commands, var_name, start_idx, end_idx, flow)
        if not cmd:
            continue

        # Add a new item for the substring variable
        items = read_step.get("items", [])
        if items:
            # Check if item already exists
            if any(item.get("store_as") == new_var for item in items):
                continue

            # Create new item based on command definition
            new_item = {
                "name": compose_name(
                    read_step.get("xmit", ""),
                    b=cmd.get("byte_index"),
                    size_b=cmd.get("size_bytes"),
                    bit=cmd.get("bit_index"),
                    size_bit=cmd.get("size_bits"),
                    label=cmd.get("label", ""),
                ),
                "byte": cmd.get("byte_index"),
                "bit": cmd.get("bit_index"),
                "store_as": f"${new_var}",
                "logical_id": "",
                "ComServiceData": "",
            }
            items.append(new_item)

    return flow, new_variables


# ---------- indexing of command defs ----------
CmdKey = Tuple[Optional[str], Optional[int], Optional[int]]
CmdMeta = Dict[str, Any]


def build_command_index(
    commands: Dict[str, Any],
) -> Tuple[Dict[CmdKey, CmdMeta], Dict[str, Any], Dict[Tuple[str, str], CmdMeta]]:
    """Return:
    - index[(xmit, byte_index, bit_index)] = {size_bytes, size_bits, label, byte_index, bit_index, has_qualifier, qualifier_pattern}
    - by_xmit[xmit] = a representative def (used when step has no items)
    - by_label[(xmit, label)] = {size_bytes, size_bits, label, byte_index, bit_index, has_qualifier, qualifier_pattern} (for ComServiceData mapping)
    """
    index: Dict[CmdKey, CmdMeta] = {}
    by_xmit: Dict[str, Any] = {}
    by_label: Dict[Tuple[str, str], CmdMeta] = {}

    for ld in commands.get("logical_definitions", []):
        xmit = ld.get("xmit")
        bidx = ld.get("byte_index")
        bitidx = ld.get("bit_index")
        label = ld.get("label") or ""

        # Check if this command has a qualifier
        qualifier = ld.get("qualifier", {})
        has_qualifier = bool(qualifier)
        qualifier_pattern = qualifier.get("pattern", "") if has_qualifier else ""

        meta = {
            "size_bytes": ld.get("size_bytes"),
            "size_bits": ld.get("size_bits"),
            "label": label,
            "byte_index": bidx,
            "bit_index": bitidx,
            "has_qualifier": has_qualifier,
            "qualifier_pattern": qualifier_pattern,
        }

        # Traditional byte/bit index
        index[(xmit, bidx, bitidx)] = meta

        # Label-based index for ComServiceData mapping
        if xmit and label:
            by_label[(xmit, label)] = meta

        # Keep a representative def per xmit for "items == []" case
        if xmit and xmit not in by_xmit:
            by_xmit[xmit] = ld

    return index, by_xmit, by_label


# ---------- renamers ----------
def find_qualifier_condition_for_variable(flow: list, variable: str) -> str:
    """Find the branch condition that uses the given variable (for qualifier type 1)."""
    for step in flow:
        if step.get("action") == "branch":
            condition = step.get("condition", "")
            if variable in condition:
                return condition
    return ""


def rename_items_in_step(
    step: Dict[str, Any],
    cmd_index: Dict[CmdKey, CmdMeta],
    label_index: Dict[Tuple[str, str], CmdMeta] = None,
    flow: list = None,
) -> None:
    """Rename step.items[] names (when items exist) and add qualifier fields."""
    xmit = step.get("xmit")
    if not xmit:
        return

    label_index = label_index or {}
    flow = flow or []

    for it in step.get("items", []):
        b = it.get("byte")
        bit = it.get("bit")

        # First try: Traditional byte/bit lookup
        meta = cmd_index.get((xmit, b, bit), {})

        # Second try: ComServiceData label mapping (if first lookup failed and ComServiceData exists)
        if not meta and label_index:
            com_service_data = it.get("ComServiceData", "")
            if com_service_data:
                meta = label_index.get((xmit, com_service_data), {})

        # Use the found metadata (or empty dict if nothing found)
        it["name"] = compose_name(
            xmit,
            b=meta.get("byte_index", b),  # Use byte_index from command def if available
            size_b=meta.get("size_bytes"),
            bit=meta.get(
                "bit_index", bit
            ),  # Use bit_index from command def if available
            size_bit=meta.get("size_bits"),
            label=meta.get("label", ""),
        )

        # Add qualifier fields if applicable
        # Rule 1: If xmit is "21EA", set qualifier_type to 1
        # Rule 2: If command has a qualifier field in command definition, set qualifier_type to 2
        if xmit == "21EA":
            it["qualifier_type"] = 1
            # Find the condition from the flow that uses this variable
            store_as = it.get("store_as", "")
            # Extract the first variable from store_as (in case of multiple like "$var1, $var2")
            if store_as:
                first_var = store_as.split(",")[0].strip()
                qualifier_condition = find_qualifier_condition_for_variable(
                    flow, first_var
                )
                it["qualifier_description"] = qualifier_condition
            else:
                it["qualifier_description"] = ""
        elif meta.get("has_qualifier"):
            it["qualifier_type"] = 2
            it["qualifier_description"] = meta.get("qualifier_pattern", "")


def rename_full_command_when_no_items(
    step: Dict[str, Any], by_xmit: Dict[str, Any]
) -> None:
    """Rename only full_command_can.name when items == []."""
    xmit = step.get("xmit")
    if not xmit:
        return
    # Prefer label from a command def for this xmit; fallback to step.title
    label = ""
    if xmit in by_xmit:
        label = by_xmit[xmit].get("label") or ""
    if not label:
        label = step.get("title", "") or ""
    new_name = compose_name(xmit, label=label)
    fc = step.get("full_command_can") or {}
    fc["name"] = new_name
    step["full_command_can"] = fc


def rename_livedata_show_items(
    flow: list,
    cmd_index: Dict[CmdKey, CmdMeta],
    label_index: Dict[Tuple[str, str], CmdMeta] = None,
) -> None:
    """Rename names inside flow[*].livedata_show[*].items[]."""
    # Build a mapping from step id to xmit (for regular steps)
    id_to_xmit = {str(s.get("id")).rstrip("."): s.get("xmit") for s in flow}

    # Build a mapping from step id to sub_step xmits (for steps with sub_steps)
    id_to_substep_xmits = {}
    for s in flow:
        step_id = str(s.get("id")).rstrip(".")
        sub_steps = s.get("sub_step", [])
        if sub_steps:
            id_to_substep_xmits[step_id] = sub_steps

    label_index = label_index or {}

    for step in flow:
        for block in step.get("livedata_show", []):
            from_id = str(block.get("from", "")).rstrip(".")

            for it in block.get("items", []):
                b = it.get("byte")
                bit = it.get("bit")

                # Try to find the correct xmit for this specific item
                xmit = None
                meta = {}

                # First, try regular step xmit (for non-sub_step cases)
                step_xmit = id_to_xmit.get(from_id)
                if step_xmit:
                    meta = cmd_index.get((step_xmit, b, bit), {})
                    if meta:
                        xmit = step_xmit

                # If no match found and step has sub_steps, try each sub_step xmit
                if not meta and from_id in id_to_substep_xmits:
                    for sub_step in id_to_substep_xmits[from_id]:
                        sub_xmit = sub_step.get("xmit")
                        if sub_xmit:
                            sub_meta = cmd_index.get((sub_xmit, b, bit), {})
                            if sub_meta:
                                xmit = sub_xmit
                                meta = sub_meta
                                break

                # Second try: ComServiceData label mapping (if first lookup failed)
                if not meta and label_index:
                    com_service_data = it.get("ComServiceData", "")
                    if com_service_data:
                        # Try with step xmit first
                        if step_xmit:
                            meta = label_index.get((step_xmit, com_service_data), {})
                            if meta:
                                xmit = step_xmit

                        # If still no match, try sub_step xmits
                        if not meta and from_id in id_to_substep_xmits:
                            for sub_step in id_to_substep_xmits[from_id]:
                                sub_xmit = sub_step.get("xmit")
                                if sub_xmit:
                                    sub_meta = label_index.get(
                                        (sub_xmit, com_service_data), {}
                                    )
                                    if sub_meta:
                                        xmit = sub_xmit
                                        meta = sub_meta
                                        break

                # Use found xmit and metadata (fallback to step_xmit if nothing found)
                if not xmit:
                    xmit = step_xmit or ""

                it["name"] = compose_name(
                    xmit,
                    b=meta.get("byte_index", b),
                    size_b=meta.get("size_bytes"),
                    bit=meta.get("bit_index", bit),
                    size_bit=meta.get("size_bits"),
                    label=meta.get("label", ""),
                )


def clean_metadata(metadata: Dict[str, Any]) -> Dict[str, Any]:
    """Remove transport_defaults section from metadata."""
    cleaned = metadata.copy()
    if "transport_defaults" in cleaned:
        del cleaned["transport_defaults"]
    return cleaned


# ---------- pipeline ----------
def merge_and_adjust(
    flow_path: Path, commands_path: Path, out_path: Path
) -> Dict[str, Any]:
    flow_src = load_json(flow_path)
    cmds_src = load_json(commands_path)

    merged = {
        "metadata": clean_metadata(flow_src.get("metadata", {})),
        "flow": flow_src.get("flow", []),
        "commands": {
            "logical_definitions": cmds_src.get("logical_definitions", []),
            "xmit_definitions": cmds_src.get("xmit_definitions", []),
        },
    }

    # Add variables section if it exists in the flow file
    if "variables" in flow_src:
        merged["variables"] = flow_src["variables"]

    # Add Javascript section if it exists in the flow file
    if "Javascript" in flow_src:
        merged["Javascript"] = flow_src["Javascript"]

    # Replace substring conditions BEFORE other processing
    updated_flow, new_vars = replace_substring_conditions(
        merged["flow"], merged["commands"]
    )
    merged["flow"] = updated_flow

    # Add new variables to variables section
    for new_var in new_vars:
        # Check if variable already exists
        existing = [
            v for v in merged["variables"] if v.get("name_var") == new_var["name_var"]
        ]
        if not existing:
            merged["variables"].append(new_var)

    cmd_index, by_xmit, label_index = build_command_index(merged["commands"])

    # pass 1: adjust flow[*]
    for step in merged["flow"]:
        items = step.get("items", [])
        if items:
            rename_items_in_step(step, cmd_index, label_index, merged["flow"])
        else:
            rename_full_command_when_no_items(step, by_xmit)

        # Also process sub_step items if they exist
        for sub_step in step.get("sub_step", []):
            sub_items = sub_step.get("items", [])
            if sub_items:
                rename_items_in_step(sub_step, cmd_index, label_index, merged["flow"])
            else:
                rename_full_command_when_no_items(sub_step, by_xmit)

    # pass 2: adjust livedata_show[*]
    rename_livedata_show_items(merged["flow"], cmd_index, label_index)

    save_json(out_path, merged)
    return merged


# ---------- CLI ----------
def main():
    ap = argparse.ArgumentParser(description="Merge flow+commands and adjust names.")
    ap.add_argument(
        "--flow",
        required=True,
        help="Path to flow JSON file (supports .txt or .json formats)",
    )
    ap.add_argument(
        "--commands",
        required=True,
        help="Path to commands JSON file (supports .txt or .json formats)",
    )
    ap.add_argument("--out", required=True, help="Output merged JSON file")
    args = ap.parse_args()

    out = merge_and_adjust(Path(args.flow), Path(args.commands), Path(args.out))
    print(f"Done. Wrote {args.out}")

    variables_count = len(out.get("variables", []))
    js_count = len(out.get("Javascript", []))

    print(
        f"Metadata: {bool(out.get('metadata'))}, "
        f"Flow steps: {len(out['flow'])}, "
        f"Command defs: {len(out['commands'].get('logical_definitions', []))}, "
        f"Variables: {variables_count}, "
        f"Javascript functions: {js_count}"
    )


if __name__ == "__main__":
    main()
