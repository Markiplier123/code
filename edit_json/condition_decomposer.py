"""
ConditionDecomposer: Handles complex condition parsing and decomposition
"""

import re
from typing import Dict, List, Any, Tuple, Optional
from .flow_utils import generate_unique_id


class ConditionDecomposer:
    """Manages condition parsing and decomposition for complex AND/OR logic"""

    def __init__(self, flow: List[Dict[str, Any]]):
        self.flow = flow

    def has_complex_or_condition(self, condition: str) -> bool:
        """Check if a condition contains OR operators that need decomposition"""
        if not condition:
            return False

        # Look for OR operators (case-insensitive)
        or_pattern = r"\s+or\s+|OR|Or|\|\|"
        return bool(re.search(or_pattern, condition))

    def decompose_or_conditions(self, condition: str) -> List[str]:
        """Decompose OR conditions into individual conditions"""
        if not condition:
            return []

        # Handle complex parentheses with AND/OR operators
        return self._parse_complex_conditions(condition)

    def _parse_complex_conditions(self, condition: str) -> List[str]:
        """Parse complex conditions with nested parentheses and AND/OR operators"""
        condition = condition.strip()

        # First check if this is a simple condition (no OR operators)
        if not self.has_complex_or_condition(condition):
            return [condition]

        # Handle the complex case with OR operators
        result = []

        # Split on OR while respecting parentheses
        or_parts = self._split_on_or_respecting_parentheses(condition)

        for part in or_parts:
            part = part.strip()
            if part:
                result.append(part)

        return result

    def _split_on_or_respecting_parentheses(self, condition: str) -> List[str]:
        """Split condition on OR operators while respecting parentheses nesting"""
        parts = []
        current_part = ""
        paren_depth = 0
        i = 0

        while i < len(condition):
            char = condition[i]

            if char == "(":
                paren_depth += 1
                current_part += char
                i += 1
            elif char == ")":
                paren_depth -= 1
                current_part += char
                i += 1
            elif paren_depth == 0:
                # We're at the top level, check for OR
                if self._is_or_at_position(condition, i):
                    # Found an OR at top level
                    if current_part.strip():
                        parts.append(current_part.strip())
                    current_part = ""
                    # Skip past the OR operator
                    i = self._skip_or_operator(condition, i)
                else:
                    current_part += char
                    i += 1
            else:
                # We're inside parentheses
                current_part += char
                i += 1

        # Add the last part
        if current_part.strip():
            parts.append(current_part.strip())

        return parts

    def _is_or_at_position(self, condition: str, pos: int) -> bool:
        """Check if there's an OR operator at the given position"""
        remaining = condition[pos:].upper()

        # Check for various OR patterns
        or_patterns = [
            r"^OR\b",  # "OR" as word
            r"^\s+OR\s+",  # " OR "
            r"^\|\|",  # "||"
        ]

        for pattern in or_patterns:
            if re.match(pattern, remaining, re.IGNORECASE):
                return True

        return False

    def _skip_or_operator(self, condition: str, pos: int) -> int:
        """Skip past the OR operator at the given position"""
        remaining = condition[pos:]

        # Match different OR patterns and return new position
        patterns = [
            (r"^OR\b", 2),
            (r"^\s+OR\s+", lambda m: len(m.group())),
            (r"^\|\|", 2),
        ]

        for pattern, skip_len in patterns:
            match = re.match(pattern, remaining, re.IGNORECASE)
            if match:
                if callable(skip_len):
                    return pos + skip_len(match)
                else:
                    return pos + skip_len

        return pos + 1  # Default: skip one character

    def create_complex_condition_chain(
        self,
        step: Dict[str, Any],
        conditions: List[str],
        original_true_target: str,
        original_false_target: str,
    ) -> List[Dict[str, Any]]:
        """Create a chain of condition steps for complex OR logic with better naming"""
        if not conditions or len(conditions) <= 1:
            return []

        new_steps = []
        step_ids = set(s["id"] for s in self.flow)
        base_id = step["id"]
        original_title = step.get("title", "Check")

        # Modify the original step to be the first in the chain
        step["condition"] = conditions[0].strip()
        step["title"] = f"{original_title} • Group 1"

        # Create intermediate steps for each remaining condition
        for i, condition in enumerate(conditions[1:], start=2):
            step_suffix = str(i)
            intermediate_id = generate_unique_id(f"{base_id}.{step_suffix}", step_ids)
            step_ids.add(intermediate_id)

            intermediate_step = {
                "id": intermediate_id,
                "title": f"{original_title} • Group {i}",
                "action": "branch",
                "condition": condition.strip(),
                "if_true_goto": original_true_target,
                "if_false_goto": (
                    original_false_target if i == len(conditions) else None
                ),
            }

            new_steps.append(intermediate_step)

        # Wire the chain: each step's false goes to the next, except the last
        if new_steps:
            step["if_false_goto"] = new_steps[0]["id"]

            for i in range(len(new_steps) - 1):
                new_steps[i]["if_false_goto"] = new_steps[i + 1]["id"]

            # Last step goes to original false target
            new_steps[-1]["if_false_goto"] = original_false_target
        else:
            step["if_false_goto"] = original_false_target

        step["if_true_goto"] = original_true_target

        return new_steps

    def update_condition_targets(
        self, step: Dict[str, Any], target_mapping: Dict[str, str]
    ):
        """Update condition step targets based on mapping"""
        if step.get("action") == "branch":
            if "if_true_goto" in step and step["if_true_goto"] in target_mapping:
                step["if_true_goto"] = target_mapping[step["if_true_goto"]]
            if "if_false_goto" in step and step["if_false_goto"] in target_mapping:
                step["if_false_goto"] = target_mapping[step["if_false_goto"]]

    def extract_condition_logic(
        self, step: Dict[str, Any]
    ) -> Optional[Tuple[str, str, str]]:
        """Extract condition logic from a branch step"""
        if step.get("action") != "branch":
            return None

        condition = step.get("condition", "")
        true_target = step.get("if_true_goto", "")
        false_target = step.get("if_false_goto", "")

        return condition, true_target, false_target

    def is_condition_step(self, step: Dict[str, Any]) -> bool:
        """Check if a step is a condition/branch step"""
        return step.get("action") == "branch" and "condition" in step
