"""
Utility functions for flow analysis and manipulation
"""

from typing import Dict, List, Any, Set, Tuple, Optional
import copy


def generate_unique_id(base_id: str, existing_ids: Set[str], suffix: str = "") -> str:
    """Generate a unique ID by incrementing numeric suffixes"""
    # First try the base_id as-is
    candidate = base_id
    if candidate not in existing_ids:
        return candidate

    # If base_id exists, try with suffix
    if suffix:
        candidate = f"{base_id}_{suffix}"
        if candidate not in existing_ids:
            return candidate
        # If that exists too, add counter
        counter = 1
        while candidate in existing_ids:
            candidate = f"{base_id}_{suffix}_{counter}"
            counter += 1
    else:
        # No suffix provided, use numeric counter
        counter = 1
        while candidate in existing_ids:
            candidate = f"{base_id}_{counter}"
            counter += 1

    return candidate


def is_id_available(id_candidate: str, existing_ids: Set[str]) -> bool:
    """Check if an ID is available for use"""
    return id_candidate not in existing_ids


def generate_scenario_name(read_step: Dict[str, Any]) -> str:
    """Generate a descriptive name for the scenario"""
    step_id = read_step.get("id", "")
    title = read_step.get("title", "")

    # Extract meaningful parts from title or ID
    if title:
        return f"Scenario_{step_id}_{title.replace(' ', '_')}"
    return f"Scenario_{step_id}"


def deep_copy_step(step: Dict[str, Any]) -> Dict[str, Any]:
    """Create a deep copy of a step"""
    return copy.deepcopy(step)


def extract_step_targets(step: Dict[str, Any]) -> List[str]:
    """Extract all target references from a step"""
    targets = []

    # Direct target
    if "target" in step and step["target"]:
        targets.append(step["target"])

    # Branch targets
    if "if_true_goto" in step and step["if_true_goto"]:
        targets.append(step["if_true_goto"])
    if "if_false_goto" in step and step["if_false_goto"]:
        targets.append(step["if_false_goto"])
    if "true_target" in step and step["true_target"]:
        targets.append(step["true_target"])
    if "false_target" in step and step["false_target"]:
        targets.append(step["false_target"])

    # Branches array
    if "branches" in step:
        for branch in step["branches"]:
            if "target" in branch and branch["target"]:
                targets.append(branch["target"])

    # Button targets
    if "buttons" in step:
        for button in step["buttons"]:
            if "target" in button and button["target"]:
                targets.append(button["target"])

    return targets


def update_step_targets(step: Dict[str, Any], target_mapping: Dict[str, str]) -> bool:
    """Update a step's targets based on mapping. Returns True if any changes were made."""
    changed = False

    # Direct target
    if "target" in step and step["target"] in target_mapping:
        step["target"] = target_mapping[step["target"]]
        changed = True

    # Branch targets
    if "if_true_goto" in step and step["if_true_goto"] in target_mapping:
        step["if_true_goto"] = target_mapping[step["if_true_goto"]]
        changed = True
    if "if_false_goto" in step and step["if_false_goto"] in target_mapping:
        step["if_false_goto"] = target_mapping[step["if_false_goto"]]
        changed = True
    if "true_target" in step and step["true_target"] in target_mapping:
        step["true_target"] = target_mapping[step["true_target"]]
        changed = True
    if "false_target" in step and step["false_target"] in target_mapping:
        step["false_target"] = target_mapping[step["false_target"]]
        changed = True

    # Branches array
    if "branches" in step:
        for branch in step["branches"]:
            if "target" in branch and branch["target"] in target_mapping:
                branch["target"] = target_mapping[branch["target"]]
                changed = True

    # Button targets
    if "buttons" in step:
        for button in step["buttons"]:
            if "target" in button and button["target"] in target_mapping:
                button["target"] = target_mapping[button["target"]]
                changed = True

    return changed
