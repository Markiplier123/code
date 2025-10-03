#!/usr/bin/env python3
"""
Multiple Store Variable Detector, Comparison Command Refactor, and Frame Bytes Filler

This script analyzes JSON flow files to perform three types of refactoring:

1. Multiple Store Splitting: Detects steps that store multiple variables
   (e.g., "store_as": "$var1, $var2, $var3") and automatically splits them into
   separate steps where each step stores only one variable.

2. Comparison Command Refactoring: Ensures variables used in comparisons have
   exactly one item with matching store_as field in their producer step.

3. Frame Bytes Filling: Detects and fills empty frame_bytes fields for CAN
   write commands based on the specification in prompt.md. Only fills empty
   frame_bytes, leaving existing ones unchanged.

Based on the analysis in prompt.md, this addresses issues where:
- Original: one step reads data and writes multiple variables at once
- Fixed: split into sequential reads so each variable has a single producer
- Write commands: missing frame_bytes get auto-calculated using CAN protocol rules

Usage:
    python multiple_store_splitter.py input.json output.json
    python multiple_store_splitter.py input.json output.json --comparison-only
    python multiple_store_splitter.py input.json output.json --frame-bytes-only

Author: Auto-generated based on prompt.md analysis
"""

import json
import copy
import re
import argparse
import traceback
from typing import Dict, List, Any, Set, Tuple, Optional


class FrameByteFiller:
    """
    Detects and fills empty frame_bytes for CAN Write Commands based on the specification
    in prompt.md. Only fills empty frame_bytes fields, leaving existing ones unchanged.

    Based on the Frame Bytes Construction Rules:
    - Single Frame (data ≤ 6 bytes): [PCI][Service][DID_High][DID_Low][Data_Bytes][Padding]
    - Multi-Frame (data > 6 bytes): Uses ISO-TP protocol with first frame pattern

    Usage:
        filler = FrameByteFiller(json_data)
        results = filler.fill_empty_frame_bytes()
    """

    def __init__(self, json_data: Dict[str, Any]):
        self.data = json_data
        self.flow = json_data.get("flow", [])

        # Try to find xmit_definitions in different locations
        self.xmit_definitions = []
        if "xmit_definitions" in json_data:
            self.xmit_definitions = json_data["xmit_definitions"]
        elif "commands" in json_data and "xmit_definitions" in json_data["commands"]:
            self.xmit_definitions = json_data["commands"]["xmit_definitions"]

        self.mutations = []  # Track all changes made

        # Create lookup table for xmit -> size_bytes mapping
        self.xmit_size_map = {}
        for xmit_def in self.xmit_definitions:
            xmit = xmit_def.get("xmit", "")
            size_bytes = xmit_def.get("size_bytes")
            if xmit and size_bytes is not None:
                self.xmit_size_map[xmit] = size_bytes

        print(
            f"Loaded {len(self.xmit_size_map)} xmit definitions for frame byte calculation"
        )

    def get_size_bytes_from_xmit(self, xmit: str) -> Optional[int]:
        """
        Get size_bytes for a given xmit by looking it up in xmit_definitions.

        Args:
            xmit: The command identifier (e.g., "2EA032", "2E02D1")

        Returns:
            size_bytes from xmit_definitions, or None if not found
        """
        return self.xmit_size_map.get(xmit)

    def find_write_commands_with_empty_frame_bytes(self) -> List[Dict[str, Any]]:
        """
        Find all write commands that have empty or missing frame_bytes fields.

        Returns:
            List of dictionaries containing step and command information that need frame_bytes filled
        """
        empty_frame_commands = []

        for step in self.flow:
            step_id = step.get("id", "")

            # Check if step has action "write"
            if step.get("action") != "write":
                continue

            # Check if step has required fields for frame byte calculation
            xmit = step.get("xmit", "")
            if not xmit or len(xmit) < 6:
                continue

            # Check full_command_can structure
            full_command_can = step.get("full_command_can", {})
            frame_bytes = full_command_can.get("frame_bytes", "")

            # Only process if frame_bytes is empty or missing
            if not frame_bytes or frame_bytes.strip() == "":
                # Get data and size information
                data = step.get("data", "")

                # First priority: Get size_bytes from xmit_definitions
                size_bytes = self.get_size_bytes_from_xmit(xmit)
                size_source = (
                    "xmit_definitions" if size_bytes is not None else "fallback"
                )

                # Fallback: Try to get size_bytes from step directly
                if size_bytes is None:
                    size_bytes = step.get("size_bytes")

                # Try to get size_bytes from items if not directly available
                if size_bytes is None:
                    items = step.get("items", [])
                    if items and len(items) > 0:
                        # Use the first item's size or estimate based on data
                        item = items[0]
                        if "size_bytes" in item:
                            size_bytes = item["size_bytes"]
                        elif "size" in item:
                            size_bytes = item["size"]

                # If still no size_bytes, estimate from data length
                if size_bytes is None and data and not data.startswith("$"):
                    # For literal hex data, calculate size
                    clean_data = data.replace(" ", "").replace("0x", "")
                    size_bytes = max(1, len(clean_data) // 2)

                # Default to 1 byte if still unknown
                if size_bytes is None:
                    size_bytes = 1
                    print(
                        f"  Warning: Could not determine size_bytes for xmit {xmit}, defaulting to 1"
                    )

                empty_frame_commands.append(
                    {
                        "step": step,
                        "step_id": step_id,
                        "xmit": xmit,
                        "data": data,
                        "size_bytes": size_bytes,
                        "full_command_can": full_command_can,
                        "size_source": size_source,
                    }
                )

        return empty_frame_commands

    def calculate_frame_bytes(self, xmit: str, data: str, size_bytes: int) -> str:
        """
        Calculate frame_bytes based on the specification in prompt.md

        Args:
            xmit: The command identifier (e.g., "2EA030", "2E02D1")
            data: The data payload (can be literal hex like "01" or variable like "$hexHeightLevel")
            size_bytes: Size of the data field in bytes

        Returns:
            Calculated frame_bytes string (e.g., "05 2E A0 30 xx xx 00 00")
        """
        # Parse xmit into service and DID components
        service = xmit[0:2].upper()
        did_high = xmit[2:4].upper()
        did_low = xmit[4:6].upper()

        # Determine data representation
        if data.startswith("$"):
            # Variable - use placeholder 'xx'
            data_bytes_list = ["xx"] * size_bytes
        else:
            # Literal hex - use actual value
            clean_data = data.replace(" ", "").replace("0x", "").upper()
            data_bytes_list = []

            # Split into byte pairs
            for i in range(0, len(clean_data), 2):
                if i + 1 < len(clean_data):
                    data_bytes_list.append(clean_data[i : i + 2])
                else:
                    # Odd length, pad with 0
                    data_bytes_list.append(clean_data[i] + "0")

            # Pad or truncate to match size_bytes
            while len(data_bytes_list) < size_bytes:
                data_bytes_list.append("00")
            data_bytes_list = data_bytes_list[:size_bytes]

        # Calculate PCI (Protocol Control Information)
        pci_value = 1 + 2 + size_bytes  # 1 service + 2 DID + data_size

        if size_bytes <= 6:
            # Single frame
            pci = f"{pci_value:02X}"

            # Build frame components
            frame_components = [pci, service, did_high, did_low] + data_bytes_list

            # Pad to 8 bytes total
            while len(frame_components) < 8:
                frame_components.append("00")

            return " ".join(frame_components)
        else:
            # Multi-frame - create first frame pattern
            total_length = pci_value
            # Build frame components for multi-frame: PCI, Total Length, Service, DID_High, DID_Low, then xx padding
            frame_components = ["10", f"{total_length:02X}", service, did_high, did_low]

            # Pad to 8 bytes total with xx
            while len(frame_components) < 8:
                frame_components.append("xx")

            return " ".join(frame_components)

    def fill_empty_frame_bytes(self) -> Dict[str, Any]:
        """
        Main method to detect and fill all empty frame_bytes fields.
        Only modifies commands that have empty or missing frame_bytes.

        Returns:
            Dictionary with results and statistics
        """
        print("Detecting write commands with empty frame_bytes...")

        # Find commands that need frame_bytes filled
        empty_frame_commands = self.find_write_commands_with_empty_frame_bytes()

        if not empty_frame_commands:
            print("No write commands with empty frame_bytes found.")
            return {
                "commands_processed": 0,
                "commands_filled": 0,
                "mutations": [],
                "refactored_data": self.data,
            }

        print(
            f"Found {len(empty_frame_commands)} write commands with empty frame_bytes"
        )

        filled_count = 0

        for cmd_info in empty_frame_commands:
            step = cmd_info["step"]
            step_id = cmd_info["step_id"]
            xmit = cmd_info["xmit"]
            data = cmd_info["data"]
            size_bytes = cmd_info["size_bytes"]
            full_command_can = cmd_info["full_command_can"]
            size_source = cmd_info["size_source"]

            try:
                # Calculate frame_bytes
                frame_bytes = self.calculate_frame_bytes(xmit, data, size_bytes)

                # Fill the frame_bytes field
                full_command_can["frame_bytes"] = frame_bytes

                # Log the mutation
                self.mutations.append(
                    (
                        "fill_frame_bytes",
                        step_id,
                        f"Filled frame_bytes: '{frame_bytes}' for xmit='{xmit}', data='{data}', size={size_bytes} (from {size_source})",
                    )
                )

                filled_count += 1
                print(
                    f"  Step {step_id}: Filled frame_bytes = '{frame_bytes}' (size_bytes={size_bytes} from {size_source})"
                )

            except Exception as e:
                print(f"  Step {step_id}: Error calculating frame_bytes - {str(e)}")
                continue

        # Update the data
        self.data["flow"] = self.flow

        print(f"\nFrame bytes filling completed:")
        print(f"  - {len(empty_frame_commands)} commands found with empty frame_bytes")
        print(f"  - {filled_count} commands successfully filled")
        print(f"  - {len(self.mutations)} mutations applied")

        return {
            "commands_processed": len(empty_frame_commands),
            "commands_filled": filled_count,
            "mutations": self.mutations,
            "refactored_data": self.data,
        }

    def validate_frame_bytes(self) -> Dict[str, Any]:
        """
        Validate the filled frame_bytes follow the correct format and rules.

        Returns:
            Dictionary with validation results
        """
        validation_results = {
            "all_frame_bytes_valid": True,
            "validation_errors": [],
        }

        for step in self.flow:
            if step.get("action") != "write":
                continue

            step_id = step.get("id", "")
            full_command_can = step.get("full_command_can", {})
            frame_bytes = full_command_can.get("frame_bytes", "")

            if frame_bytes and frame_bytes.strip():
                # Check basic format (should be hex bytes separated by spaces)
                frame_parts = frame_bytes.strip().split()

                # Basic validation rules
                if len(frame_parts) < 4:
                    validation_results["all_frame_bytes_valid"] = False
                    validation_results["validation_errors"].append(
                        f"Step {step_id}: frame_bytes too short - {frame_bytes}"
                    )
                    continue

                # Check if all parts are valid hex (or xx placeholders)
                for i, part in enumerate(frame_parts):
                    if part != "xx":
                        try:
                            int(part, 16)
                            if len(part) != 2:
                                raise ValueError("Not 2-digit hex")
                        except ValueError:
                            validation_results["all_frame_bytes_valid"] = False
                            validation_results["validation_errors"].append(
                                f"Step {step_id}: Invalid hex byte '{part}' in frame_bytes"
                            )
                            break

        return validation_results

    def print_mutation_summary(self):
        """Print a summary of all mutations applied"""
        if not self.mutations:
            print("No frame_bytes mutations were applied.")
            return

        print(
            f"\nFrame Bytes Mutation Summary ({len(self.mutations)} total mutations):"
        )
        print("-" * 60)

        for mutation_type, step_id, description in self.mutations:
            print(f"[{mutation_type}] {step_id}: {description}")


class MultipleStoreSplitter:
    """Detects and splits steps that store multiple variables into separate steps"""

    def __init__(self, json_data: Dict[str, Any]):
        self.data = json_data
        self.flow = json_data.get("flow", [])
        self.by_id = {step["id"]: step for step in self.flow}
        self.mutations = []  # Track all changes made

    def detect_multiple_store_steps(self) -> List[Dict[str, Any]]:
        """
        Detect steps that need to be split based on the corrected logic from prompt.md:

        1. If any item.store_as contains multiple variables → Split by that item only
        2. If no item has multi-store but step's store_as lists many variables and
           items[] already map them one-by-one → Do not split (don't refactor)

        Returns:
            List of steps that need to be split
        """
        multiple_store_steps = []

        for step in self.flow:
            # Check if any item has multiple variables in its store_as
            items = step.get("items", [])
            found_multi_store_item = False

            for item in items:
                item_store_as = item.get("store_as", "")
                if isinstance(item_store_as, str) and item_store_as.strip():
                    item_variables = [
                        var.strip() for var in item_store_as.split(",") if var.strip()
                    ]
                    if len(item_variables) > 1:
                        # This is the "multi-store inside a single item" pattern (suspension case)
                        # We should split this
                        found_multi_store_item = True
                        step_info = {
                            "step": step,
                            "original_store_as": step.get("store_as", ""),
                            "variables": item_variables,
                            "variable_count": len(item_variables),
                            "split_reason": "multi-store item found",
                            "multi_store_item": item,
                        }
                        multiple_store_steps.append(step_info)
                        print(
                            f"Found step '{step['id']}' with item containing {len(item_variables)} variables: {item_variables}"
                        )
                        break  # Only process the first multi-store item found

            # If no item has multi-store, check if this is the force monitor pattern
            if not found_multi_store_item:
                step_store_as = step.get("store_as", "")
                if isinstance(step_store_as, str) and step_store_as.strip():
                    step_variables = [
                        var.strip() for var in step_store_as.split(",") if var.strip()
                    ]
                    if len(step_variables) > 1:
                        # Check if items already map these variables one-by-one
                        item_variables = []
                        for item in items:
                            item_store_as = item.get("store_as", "")
                            if isinstance(item_store_as, str) and item_store_as.strip():
                                item_vars = [
                                    var.strip()
                                    for var in item_store_as.split(",")
                                    if var.strip()
                                ]
                                item_variables.extend(item_vars)

                        if (
                            set(step_variables) == set(item_variables)
                            and len(items) > 1
                        ):
                            # This is the "one read with many single-store items" pattern (force monitor case)
                            # Do not split - this is correct as-is
                            print(
                                f"Skipping step '{step['id']}' - has {len(items)} items with single-store each (force monitor pattern)"
                            )
                        else:
                            # This might be an edge case - step has multi-store but no items or items don't match
                            print(
                                f"Warning: Step '{step['id']}' has multi-store at step level but items don't match expected pattern"
                            )

        return multiple_store_steps

    def generate_split_step_ids(
        self, original_id: str, variable_count: int
    ) -> List[str]:
        """
        Generate new step IDs for split steps.

        Following the pattern from prompt.md:
        - Original: "14"
        - Split into: "14_A", "14_B", "14_C"

        Args:
            original_id: The original step ID
            variable_count: Number of variables to split into

        Returns:
            List of new step IDs
        """
        new_ids = []
        for i in range(variable_count):
            suffix = chr(65 + i)  # A, B, C, D, etc.
            new_id = f"{original_id}_{suffix}"
            new_ids.append(new_id)
        return new_ids

    def create_split_steps(self, step_info: Dict[str, Any]) -> List[Dict[str, Any]]:
        """
        Create individual steps for each variable from a multiple-store step.

        Based on the corrected logic from prompt.md:
        - For each variable, create one new read step that contains just one item
        - The item should store only that specific variable

        Args:
            step_info: Dictionary containing step information and variables

        Returns:
            List of new individual steps
        """
        original_step = step_info["step"]
        variables = step_info["variables"]
        original_id = original_step["id"]
        multi_store_item = step_info.get("multi_store_item")

        # Generate new step IDs
        new_ids = self.generate_split_step_ids(original_id, len(variables))
        split_steps = []

        for i, (variable, new_id) in enumerate(zip(variables, new_ids)):
            # Create a deep copy of the original step
            new_step = copy.deepcopy(original_step)

            # Update the step ID and store_as
            new_step["id"] = new_id
            new_step["store_as"] = variable

            # Update title to indicate which variable this step handles
            original_title = original_step.get("title", "")
            if original_title:
                new_step["title"] = f"{original_title} - {variable}"
            else:
                new_step["title"] = f"Store {variable}"

            # Create exactly one item for this variable based on the multi-store item
            if multi_store_item:
                # Create a single item for this specific variable
                new_item = copy.deepcopy(multi_store_item)
                new_item["store_as"] = variable

                # Update item identifiers to be unique for this variable
                if "name" in new_item:
                    original_name = new_item["name"]
                    # Add suffix to make item name unique (e.g., serviceStatus_1, serviceStatus_2, etc.)
                    new_item["name"] = f"{original_name}_{i+1}"

                # Set the items array to contain only this one item
                new_step["items"] = [new_item]
            else:
                # Fallback: if no multi_store_item found, create type-specific items
                if "items" in original_step and original_step["items"]:
                    new_step["items"] = self._create_variable_specific_items(
                        original_step["items"], variable, i
                    )

            # Special handling for different variable types based on naming patterns
            # Removed _apply_variable_type_specifics as live data logic is no longer needed

            split_steps.append(new_step)

            print(
                f"  Created step '{new_id}' for variable '{variable}' with single item"
            )

        return split_steps

    def _create_variable_specific_items(
        self, original_items: List[Dict], variable: str, index: int
    ) -> List[Dict]:
        """
        Create type-specific items for each variable based on its name and type.

        Based on prompt.md analysis:
        - $HeightLevelStatus (hex-typed) → ...serviceStatus_1
        - $StrHeightLevelStatus (string) → ...serviceStatus_2
        - $HeightLevel (human-readable/live) → ...serviceStatus_3
        """
        if not original_items:
            return []

        # Create new items list with updated identifiers
        new_items = []

        for item in original_items:
            new_item = copy.deepcopy(item)

            # Update item identifiers to be unique for this variable
            if "name" in new_item:
                base_name = new_item["name"]
                # Remove any existing suffix numbers
                base_name = re.sub(r"_\d+$", "", base_name)
                new_item["name"] = f"{base_name}_{index + 1}"

            if "key" in new_item:
                base_key = new_item["key"]
                base_key = re.sub(r"_\d+$", "", base_key)
                new_item["key"] = f"{base_key}_{index + 1}"

            # Set data type based on variable name patterns
            if variable.lower().startswith("$str"):
                new_item["type"] = "string"
            elif "level" in variable.lower() and not variable.lower().startswith(
                "$str"
            ):
                if "status" in variable.lower():
                    new_item["type"] = "hex"
                else:
                    new_item["type"] = "live"  # For human-readable display

            new_items.append(new_item)

        return new_items

    def _should_mark_as_live_data(self, step: Dict[str, Any]) -> bool:
        """
        Determine if a step should be marked as live data based on conversion type.
        This method is no longer used since live data logic has been removed.

        Args:
            step: The step to check

        Returns:
            False (always, since live data logic is removed)
        """
        return False

    def apply_live_data_flags_to_livedata_steps(self):
        """
        This method has been removed as the live data logic is no longer needed.
        """
        print("Live data flag application has been disabled.")
        pass

    def _should_mark_livedata_item_as_live(self, item: Dict[str, Any]) -> bool:
        """
        This method has been removed as the live data logic is no longer needed.

        Args:
            item: The livedata item to check

        Returns:
            False (always, since live data logic is removed)
        """
        return False

    def update_references_to_split_steps(self, original_id: str, new_ids: List[str]):
        """
        Update all references in the flow that point to the original step.

        The first split step (e.g., "14_A") becomes the new target for any
        references to the original step (e.g., "14").
        """
        if not new_ids:
            return

        # The first split step becomes the main target
        primary_target = new_ids[0]

        # Update all steps that reference the original step
        for step in self.flow:
            step_id = step.get("id", "")

            # Skip the split steps themselves
            if step_id in new_ids:
                continue

            updated_fields = []

            # Check various reference fields
            reference_fields = [
                "target",
                "if_true_goto",
                "if_false_goto",
                "true_target",
                "false_target",
            ]

            for field in reference_fields:
                if field in step and step[field] == original_id:
                    step[field] = primary_target
                    updated_fields.append(f"{field}: {original_id} -> {primary_target}")

            # Check button targets
            if "buttons" in step:
                for button in step.get("buttons", []):
                    if button.get("target") == original_id:
                        button["target"] = primary_target
                        updated_fields.append(
                            f"button target: {original_id} -> {primary_target}"
                        )

            # Check livedata_show references
            if "livedata_show" in step:
                for show_config in step.get("livedata_show", []):
                    if show_config.get("from") == original_id:
                        # Update each livedata item to map to the correct split step based on store_as
                        if "items" in show_config:
                            for livedata_item in show_config["items"]:
                                livedata_store_as = livedata_item.get("store_as", "")

                                # Find the correct split step that stores this variable
                                target_step_id = None
                                target_item_name = None

                                for split_step_id in new_ids:
                                    split_step = self.by_id.get(split_step_id)
                                    if (
                                        split_step
                                        and split_step.get("store_as")
                                        == livedata_store_as
                                    ):
                                        target_step_id = split_step_id
                                        # Get the item name from this split step
                                        split_items = split_step.get("items", [])
                                        if split_items:
                                            target_item_name = split_items[0].get(
                                                "name", ""
                                            )
                                        break

                                # Update the livedata reference if we found the correct split step
                                if target_step_id:
                                    original_from = show_config.get("from")
                                    show_config["from"] = target_step_id
                                    updated_fields.append(
                                        f"livedata from: {original_from} -> {target_step_id} (for {livedata_store_as})"
                                    )

                                    # Update item name to match the split step's item name
                                    if target_item_name:
                                        original_item_name = livedata_item.get(
                                            "name", ""
                                        )
                                        if original_item_name != target_item_name:
                                            livedata_item["name"] = target_item_name
                                            updated_fields.append(
                                                f"livedata item name: {original_item_name} -> {target_item_name} (for {livedata_store_as})"
                                            )
                                else:
                                    # Fallback to first split step if no specific match found
                                    show_config["from"] = primary_target
                                    updated_fields.append(
                                        f"livedata from: {original_id} -> {primary_target} (fallback)"
                                    )

            if updated_fields:
                self.mutations.append(
                    (
                        "updated_references",
                        step_id,
                        f"Updated references: {'; '.join(updated_fields)}",
                    )
                )

    def split_multiple_store_steps(self) -> Dict[str, Any]:
        """
        Main method to detect and split all multiple-store steps.

        Returns:
            Dictionary with results and statistics
        """
        print("Detecting steps with multiple store variables...")

        # Detect steps that need splitting
        multiple_store_steps = self.detect_multiple_store_steps()

        if not multiple_store_steps:
            print("No steps with multiple store variables found.")
            return {
                "total_steps_processed": 0,
                "total_variables_split": 0,
                "mutations": [],
                "refactored_data": self.data,
            }

        print(f"\nFound {len(multiple_store_steps)} steps that need splitting")

        # Create new flow with split steps
        new_flow = []
        steps_to_remove = set()  # Track original steps to remove

        for step in self.flow:
            step_id = step["id"]

            # Check if this step needs to be split
            step_info = next(
                (
                    info
                    for info in multiple_store_steps
                    if info["step"]["id"] == step_id
                ),
                None,
            )

            if step_info:
                # Create split steps for this multiple-store step
                split_steps = self.create_split_steps(step_info)

                # Add all split steps to the new flow
                new_flow.extend(split_steps)

                # Track this original step for removal
                steps_to_remove.add(step_id)

                # Update by_id mapping with new steps
                for split_step in split_steps:
                    self.by_id[split_step["id"]] = split_step

                # Track the mutation
                variable_names = ", ".join(step_info["variables"])
                new_step_ids = [s["id"] for s in split_steps]
                self.mutations.append(
                    (
                        "split_multiple_store",
                        step_id,
                        f"Split into {len(split_steps)} steps ({', '.join(new_step_ids)}) for variables: {variable_names}",
                    )
                )

                # Update references to point to the split steps
                self.update_references_to_split_steps(step_id, new_step_ids)

            else:
                # Keep regular steps as-is
                new_flow.append(step)

        # Update the flow
        self.flow = new_flow
        self.data["flow"] = new_flow

        # Generate statistics
        total_variables_split = sum(
            len(info["variables"]) for info in multiple_store_steps
        )

        print(f"\nSplitting completed:")
        print(f"  - {len(multiple_store_steps)} original steps split")
        print(f"  - {total_variables_split} variables separated")
        print(f"  - {len(self.mutations)} total mutations applied")

        return {
            "total_steps_processed": len(multiple_store_steps),
            "total_variables_split": total_variables_split,
            "mutations": self.mutations,
            "refactored_data": self.data,
        }

    def validate_split_results(self) -> Dict[str, Any]:
        """
        Validate the results of the splitting operation.

        Returns:
            Dictionary with validation results
        """
        validation_results = {
            "no_multiple_stores_remaining": True,
            "all_references_valid": True,
            "issues": [],
        }

        # Check 1: No multiple store_as fields should remain
        for step in self.flow:
            store_as = step.get("store_as", "")
            if isinstance(store_as, str) and "," in store_as:
                variables = [var.strip() for var in store_as.split(",") if var.strip()]
                if len(variables) > 1:
                    validation_results["no_multiple_stores_remaining"] = False
                    validation_results["issues"].append(
                        f"Step '{step['id']}' still has multiple store variables: {store_as}"
                    )

        # Check 2: All references should point to valid step IDs
        all_step_ids = set(step["id"] for step in self.flow)

        for step in self.flow:
            # Check various reference fields
            reference_fields = ["target", "if_true_goto", "if_false_goto"]

            for field in reference_fields:
                if field in step and step[field] and step[field] not in all_step_ids:
                    validation_results["all_references_valid"] = False
                    validation_results["issues"].append(
                        f"Step '{step['id']}' has invalid {field}: {step[field]}"
                    )

            # Check livedata references
            if "livedata_show" in step:
                for show_config in step.get("livedata_show", []):
                    if (
                        "from" in show_config
                        and show_config["from"] not in all_step_ids
                    ):
                        validation_results["all_references_valid"] = False
                        validation_results["issues"].append(
                            f"Step '{step['id']}' has invalid livedata from: {show_config['from']}"
                        )

        # Overall validation result
        validation_results["all_checks_passed"] = (
            validation_results["no_multiple_stores_remaining"]
            and validation_results["all_references_valid"]
        )

        return validation_results

    def print_mutation_summary(self):
        """Print a summary of all mutations applied"""
        if not self.mutations:
            print("No mutations were applied.")
            return

        print(f"\nMutation Summary ({len(self.mutations)} total mutations):")
        print("-" * 60)

        mutation_counts = {}
        for mutation_type, step_id, description in self.mutations:
            mutation_counts[mutation_type] = mutation_counts.get(mutation_type, 0) + 1
            print(f"[{mutation_type}] {step_id}: {description}")

        print("\nMutation Type Summary:")
        for mutation_type, count in mutation_counts.items():
            print(f"  - {mutation_type}: {count}")


class ComparisonCommandRefactor:
    """
    Detects and refactors commands for comparison based on the rules from prompt.md:

    Rule: When a flow step uses a variable for comparison (e.g., $TestResults == 0x01),
    the step that stores that variable must have:
    1. Exactly one item in the items array
    2. That single item's store_as value must match the variable name being used in comparisons
    3. The item represents the consolidated data that will be compared
    """

    def __init__(self, json_data: Dict[str, Any]):
        self.data = json_data
        self.flow = json_data.get("flow", [])
        self.by_id = {step["id"]: step for step in self.flow}
        self.mutations = []  # Track all changes made

    def find_comparison_variables(self) -> Dict[str, List[Dict[str, Any]]]:
        """
        Find all variables used in comparisons throughout the flow.

        Returns:
            Dictionary mapping variable names to list of steps that use them in comparisons
        """
        comparison_variables = {}

        # Regex patterns to find variable comparisons
        comparison_patterns = [
            r"\$(\w+)\s*[!=<>]=",  # $variable == or != or >= etc.
            r"\$(\w+)\s*[<>]",  # $variable < or >
            r"\$(\w+)\.[\w()]+",  # $variable.method() calls
        ]

        for step in self.flow:
            step_id = step.get("id", "")

            # Check condition field (branch steps)
            condition = step.get("condition", "")
            if condition:
                for pattern in comparison_patterns:
                    matches = re.findall(pattern, condition)
                    for var_name in matches:
                        full_var_name = f"${var_name}"
                        if full_var_name not in comparison_variables:
                            comparison_variables[full_var_name] = []
                        comparison_variables[full_var_name].append(
                            {
                                "step_id": step_id,
                                "step": step,
                                "usage_type": "condition",
                                "usage_context": condition,
                            }
                        )

            # Check JavaScript expressions
            js_expressions = step.get("Javascript Expression", [])
            for expr in js_expressions:
                for pattern in comparison_patterns:
                    matches = re.findall(pattern, str(expr))
                    for var_name in matches:
                        full_var_name = f"${var_name}"
                        if full_var_name not in comparison_variables:
                            comparison_variables[full_var_name] = []
                        comparison_variables[full_var_name].append(
                            {
                                "step_id": step_id,
                                "step": step,
                                "usage_type": "javascript",
                                "usage_context": expr,
                            }
                        )

        return comparison_variables

    def find_variable_producers(self) -> Dict[str, Dict[str, Any]]:
        """
        Find all steps that produce/store variables.

        Returns:
            Dictionary mapping variable names to their producer step information
        """
        producers = {}

        for step in self.flow:
            store_as = step.get("store_as", "")
            if store_as and store_as.startswith("$"):
                producers[store_as] = {
                    "step_id": step["id"],
                    "step": step,
                    "items": step.get("items", []),
                    "items_count": len(step.get("items", [])),
                }

        return producers

    def detect_comparison_violations(self) -> List[Dict[str, Any]]:
        """
        Detect variables that violate the comparison rule:
        - Used in comparisons but their producer step has multiple items or wrong store_as
        - Producer step has no items array (needs to be created)
        - Producer step has multiple items with empty store_as fields

        Returns:
            List of violation information dictionaries
        """
        violations = []

        comparison_vars = self.find_comparison_variables()
        producers = self.find_variable_producers()

        for var_name, usages in comparison_vars.items():
            if var_name not in producers:
                violations.append(
                    {
                        "type": "missing_producer",
                        "variable": var_name,
                        "usages": usages,
                        "issue": f"Variable {var_name} used in comparisons but no producer step found",
                    }
                )
                continue

            producer_info = producers[var_name]
            producer_step = producer_info["step"]
            items = producer_info["items"]
            step_action = producer_step.get("action", "")

            # Skip non-read actions (but allow 'choice' to be checked for violations)
            # Choice steps should not get missing items created, but can have other violations
            if step_action not in ["read", "choice"]:
                continue

            # Skip creating missing items for choice actions
            # Choice steps get their values from user selections, not ECU reads
            if len(items) == 0 and step_action == "choice":
                continue

            # Check if step has no items array at all (only for read actions)
            if len(items) == 0:
                violations.append(
                    {
                        "type": "missing_items",
                        "variable": var_name,
                        "producer_step_id": producer_info["step_id"],
                        "producer_step": producer_step,
                        "items_count": 0,
                        "items": items,
                        "usages": usages,
                        "issue": f"Variable {var_name} producer has no items array, needs to create one item with store_as='{var_name}'",
                    }
                )
                continue

            # Check Rule 1: Must have exactly one item
            if len(items) != 1:
                # Check if all items have empty store_as - this suggests consolidation needed
                empty_store_as_count = sum(
                    1 for item in items if not item.get("store_as", "").strip()
                )

                if empty_store_as_count == len(items):
                    violations.append(
                        {
                            "type": "multiple_items_empty_store_as",
                            "variable": var_name,
                            "producer_step_id": producer_info["step_id"],
                            "producer_step": producer_step,
                            "items_count": len(items),
                            "items": items,
                            "usages": usages,
                            "issue": f"Variable {var_name} producer has {len(items)} items with empty store_as, needs consolidation into 1 item",
                        }
                    )
                else:
                    violations.append(
                        {
                            "type": "multiple_items",
                            "variable": var_name,
                            "producer_step_id": producer_info["step_id"],
                            "producer_step": producer_step,
                            "items_count": len(items),
                            "items": items,
                            "usages": usages,
                            "issue": f"Variable {var_name} producer has {len(items)} items, must have exactly 1",
                        }
                    )
                continue

            # Check Rule 2: Single item's store_as must match variable name
            single_item = items[0]
            item_store_as = single_item.get("store_as", "")

            if item_store_as != var_name:
                violations.append(
                    {
                        "type": "wrong_item_store_as",
                        "variable": var_name,
                        "producer_step_id": producer_info["step_id"],
                        "producer_step": producer_step,
                        "expected_store_as": var_name,
                        "actual_store_as": item_store_as,
                        "item": single_item,
                        "usages": usages,
                        "issue": f"Variable {var_name} item store_as is '{item_store_as}', should be '{var_name}'",
                    }
                )

        return violations

    def refactor_comparison_violations(
        self, violations: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """
        Refactor violations to comply with comparison rules.

        Args:
            violations: List of violation dictionaries from detect_comparison_violations

        Returns:
            Dictionary with refactoring results and statistics
        """
        refactored_count = 0

        for violation in violations:
            violation_type = violation["type"]
            variable = violation["variable"]

            if violation_type == "multiple_items":
                # Convert multiple items to single consolidated item
                self._consolidate_multiple_items(violation)
                refactored_count += 1

            elif violation_type == "multiple_items_empty_store_as":
                # Convert multiple items with empty store_as to single consolidated item
                self._consolidate_multiple_items(violation)
                refactored_count += 1

            elif violation_type == "missing_items":
                # Create a single item for the variable
                self._create_missing_item(violation)
                refactored_count += 1

            elif violation_type == "wrong_item_store_as":
                # Fix the single item's store_as field
                self._fix_item_store_as(violation)
                refactored_count += 1

            elif violation_type == "missing_producer":
                # This requires manual intervention - log the issue
                print(f"WARNING: {violation['issue']} - Manual intervention required")

        return {
            "violations_found": len(violations),
            "violations_refactored": refactored_count,
            "mutations": self.mutations,
        }

    def _consolidate_multiple_items(self, violation: Dict[str, Any]):
        """
        Consolidate multiple items into a single item for comparison compatibility.

        Based on the prompt.md example:
        - Original: 4 separate 1-bit items (30111, 30112, 30113, 30114)
        - Refactored: 1 consolidated 4-bit item containing all status information
        """
        producer_step = violation["producer_step"]
        variable = violation["variable"]
        items = violation["items"]

        # Handle the case where there are no items (create a basic item)
        if not items:
            print(
                f"  WARNING: Variable {variable} has no items - creating a basic placeholder item"
            )
            consolidated_item = {
                "name": f"{variable}_consolidated",
                "byte": 0,
                "bit": 0,
                "store_as": variable,
                "logical_id": "",
            }
        else:
            # Create consolidated item name based on the pattern from prompt.md
            first_item = items[0]
            base_name = first_item.get("name", "")

            # Extract base components and create consolidated name
            # Pattern: 3103D003_4_0_0_4_actuatorCalibrationFlag (4-bit instead of 1-bit)
            if "_1_" in base_name:  # Replace single bit with multi-bit
                consolidated_name = base_name.replace("_1_", f"_{len(items)}_")
                # Remove specific flag suffix and make it generic
                consolidated_name = re.sub(r"Flag$", "Flag", consolidated_name)
            else:
                consolidated_name = f"{base_name}_consolidated"

            # Create the consolidated item
            consolidated_item = {
                "name": consolidated_name,
                "byte": first_item.get("byte", 0),
                "bit": first_item.get("bit", 0),
                "store_as": variable,  # Must match the comparison variable
                "logical_id": first_item.get("logical_id", ""),
            }

        # Update the producer step
        producer_step["items"] = [consolidated_item]

        # Log the mutation
        self.mutations.append(
            (
                "consolidate_items",
                producer_step["id"],
                f"Consolidated {len(items)} items into single item for variable {variable}",
            )
        )

        print(
            f"  Consolidated {len(items)} items into single item for {variable} in step {producer_step['id']}"
        )

    def _create_missing_item(self, violation: Dict[str, Any]):
        """
        Create a missing item for a variable that has no items array.

        Based on prompt_1.md examples like ID 8.1.3 (vehicle line check):
        - Create a single item with appropriate name, byte, bit, and store_as
        """
        producer_step = violation["producer_step"]
        variable = violation["variable"]

        # Get command information from the step
        xmit = producer_step.get("xmit", "")
        logical_id = producer_step.get("logical_id", "")

        # Create a basic item based on the variable name and command
        variable_name = variable.replace("$", "")

        if xmit:
            item_name = f"{xmit}_{variable_name}"
        else:
            item_name = f"{variable_name}_data"

        # Create the item
        new_item = {
            "name": item_name,
            "byte": 0,
            "bit": 0,
            "store_as": variable,
            "logical_id": logical_id,
        }

        # Add the item to the producer step
        producer_step["items"] = [new_item]

        # Log the mutation
        self.mutations.append(
            (
                "create_missing_item",
                producer_step["id"],
                f"Created missing item for variable {variable}",
            )
        )

        print(f"  Created missing item for {variable} in step {producer_step['id']}")

    def _fix_item_store_as(self, violation: Dict[str, Any]):
        """
        Fix the store_as field of a single item to match the comparison variable.
        """
        producer_step = violation["producer_step"]
        variable = violation["variable"]
        item = violation["item"]
        old_store_as = violation["actual_store_as"]

        # Update the item's store_as field
        item["store_as"] = variable

        # Log the mutation
        self.mutations.append(
            (
                "fix_item_store_as",
                producer_step["id"],
                f"Changed item store_as from '{old_store_as}' to '{variable}'",
            )
        )

        print(f"  Fixed item store_as to {variable} in step {producer_step['id']}")

    def refactor_all_comparison_violations(self) -> Dict[str, Any]:
        """
        Main method to detect and refactor all comparison violations.

        Returns:
            Dictionary with results and statistics
        """
        print("Detecting comparison rule violations...")

        # Detect violations
        violations = self.detect_comparison_violations()

        # Also detect display-only variables for informational purposes
        display_only = self.detect_display_only_variables()

        if not violations:
            print("No comparison rule violations found.")
            if display_only:
                print(
                    f"\nFound {len(display_only)} display-only variables (no action needed):"
                )
                for var_info in display_only:
                    print(
                        f"  - {var_info['variable']} (used only for display, has {var_info['items_count']} items)"
                    )
            return {
                "violations_found": 0,
                "violations_refactored": 0,
                "mutations": [],
                "display_only_variables": display_only,
                "refactored_data": self.data,
            }

        print(f"\nFound {len(violations)} comparison rule violations:")
        for violation in violations:
            print(f"  - {violation['type']}: {violation['issue']}")

        if display_only:
            print(
                f"\nFound {len(display_only)} display-only variables (no action needed):"
            )
            for var_info in display_only:
                print(
                    f"  - {var_info['variable']} (used only for display, has {var_info['items_count']} items)"
                )

        # Refactor violations
        results = self.refactor_comparison_violations(violations)

        # Update the data
        self.data["flow"] = self.flow
        results["refactored_data"] = self.data
        results["display_only_variables"] = display_only

        print(f"\nComparison refactoring completed:")
        print(f"  - {results['violations_found']} violations found")
        print(f"  - {results['violations_refactored']} violations refactored")
        print(f"  - {len(results['mutations'])} mutations applied")
        if display_only:
            print(f"  - {len(display_only)} display-only variables identified")

        return results

    def detect_display_only_variables(self) -> List[Dict[str, Any]]:
        """
        Detect variables that are only used for display (livedata) and not for comparison.
        These might not need the strict comparison rules.

        Returns:
            List of display-only variable information
        """
        producers = self.find_variable_producers()
        comparison_vars = self.find_comparison_variables()

        display_only = []

        for var_name, producer_info in producers.items():
            if var_name not in comparison_vars:
                # Check if it's used in livedata_show
                used_in_livedata = False
                for step in self.flow:
                    if "livedata_show" in step:
                        for show_config in step["livedata_show"]:
                            if show_config.get("from") == producer_info["step_id"]:
                                used_in_livedata = True
                                break
                    if used_in_livedata:
                        break

                if used_in_livedata:
                    display_only.append(
                        {
                            "variable": var_name,
                            "producer_step_id": producer_info["step_id"],
                            "producer_step": producer_info["step"],
                            "items_count": len(producer_info["items"]),
                            "usage_type": "display_only",
                        }
                    )

        return display_only

    def validate_comparison_rules(self) -> Dict[str, Any]:
        """
        Validate that all comparison rules are properly followed.

        Returns:
            Dictionary with validation results
        """
        violations = self.detect_comparison_violations()
        display_only = self.detect_display_only_variables()

        validation_results = {
            "all_comparisons_valid": len(violations) == 0,
            "violations_count": len(violations),
            "violations": violations,
            "display_only_variables": display_only,
            "display_only_count": len(display_only),
        }

        return validation_results

    def print_mutation_summary(self):
        """Print a summary of all mutations applied"""
        if not self.mutations:
            print("No comparison mutations were applied.")
            return

        print(f"\nComparison Mutation Summary ({len(self.mutations)} total mutations):")
        print("-" * 60)

        for mutation_type, step_id, description in self.mutations:
            print(f"[{mutation_type}] {step_id}: {description}")

        mutation_counts = {}
        for mutation_type, step_id, description in self.mutations:
            mutation_counts[mutation_type] = mutation_counts.get(mutation_type, 0) + 1

        print("\nComparison Mutation Type Summary:")
        for mutation_type, count in mutation_counts.items():
            print(f"  - {mutation_type}: {count}")


def load_and_split_json(input_file: str, output_file: str) -> bool:
    """
    Load JSON file, split multiple-store steps, and save the result.

    Args:
        input_file: Path to input JSON file
        output_file: Path to output JSON file

    Returns:
        True if successful, False otherwise
    """
    try:
        print(f"Loading JSON from: {input_file}")

        # Load the JSON data
        with open(input_file, "r", encoding="utf-8") as f:
            data = json.load(f)

        # Create splitter and process
        splitter = MultipleStoreSplitter(data)
        split_results = splitter.split_multiple_store_steps()

        # Print mutation summary for split operations
        splitter.print_mutation_summary()

        # Create comparison refactor and process
        print(f"\n{'='*60}")
        print("PHASE 2: COMPARISON COMMAND REFACTORING")
        print(f"{'='*60}")

        comparison_refactor = ComparisonCommandRefactor(data)
        comparison_results = comparison_refactor.refactor_all_comparison_violations()

        # Print comparison mutation summary
        comparison_refactor.print_mutation_summary()

        # Create frame byte filler and process
        print(f"\n{'='*60}")
        print("PHASE 3: FRAME BYTES FILLING")
        print(f"{'='*60}")

        frame_filler = FrameByteFiller(data)
        frame_results = frame_filler.fill_empty_frame_bytes()

        # Print frame bytes mutation summary
        frame_filler.print_mutation_summary()

        # Validate split results
        validation = splitter.validate_split_results()
        print(f"\nSplit Validation Results:")
        print("-" * 30)
        for check, passed in validation.items():
            if check != "issues" and check != "all_checks_passed":
                status = "✓" if passed else "✗"
                print(f"  {status} {check}")

        # Validate comparison results
        comparison_validation = comparison_refactor.validate_comparison_rules()
        print(f"\nComparison Validation Results:")
        print("-" * 30)
        status = "✓" if comparison_validation["all_comparisons_valid"] else "✗"
        print(f"  {status} all_comparisons_valid")
        print(
            f"  Found {comparison_validation['violations_count']} remaining violations"
        )

        # Validate frame bytes results
        frame_validation = frame_filler.validate_frame_bytes()
        print(f"\nFrame Bytes Validation Results:")
        print("-" * 30)
        status = "✓" if frame_validation["all_frame_bytes_valid"] else "✗"
        print(f"  {status} all_frame_bytes_valid")
        if frame_validation["validation_errors"]:
            print(
                f"  Found {len(frame_validation['validation_errors'])} validation errors"
            )
            for error in frame_validation["validation_errors"]:
                print(f"    - {error}")

        if validation["issues"]:
            print(f"\nValidation Issues:")
            for issue in validation["issues"]:
                print(f"  - {issue}")

        # Save the refactored data (use comparison_results since it contains the final data)
        print(f"\nSaving refactored data to: {output_file}")
        with open(output_file, "w", encoding="utf-8") as f:
            json.dump(
                comparison_results["refactored_data"], f, indent=2, ensure_ascii=False
            )

        # Print final summary
        print(f"\n{'='*80}")
        print("REFACTORING COMPLETED SUCCESSFULLY")
        print(f"{'='*80}")
        print(f"Steps processed: {split_results['total_steps_processed']}")
        print(f"Variables split: {split_results['total_variables_split']}")
        print(f"Split mutations: {len(split_results['mutations'])}")
        print(f"Comparison violations found: {comparison_results['violations_found']}")
        print(
            f"Comparison violations fixed: {comparison_results['violations_refactored']}"
        )
        print(f"Comparison mutations: {len(comparison_results['mutations'])}")
        print(f"Frame bytes commands processed: {frame_results['commands_processed']}")
        print(f"Frame bytes commands filled: {frame_results['commands_filled']}")
        print(f"Frame bytes mutations: {len(frame_results['mutations'])}")
        print(
            f"Split validation passed: {'✓' if validation['all_checks_passed'] else '✗'}"
        )
        print(
            f"Comparison validation passed: {'✓' if comparison_validation['all_comparisons_valid'] else '✗'}"
        )
        print(
            f"Frame bytes validation passed: {'✓' if frame_validation['all_frame_bytes_valid'] else '✗'}"
        )

        overall_success = (
            validation["all_checks_passed"]
            and comparison_validation["all_comparisons_valid"]
            and frame_validation["all_frame_bytes_valid"]
        )
        return overall_success

    except Exception as e:
        print(f"Error processing {input_file}: {str(e)}")
        import traceback

        traceback.print_exc()
        return False


def fill_frame_bytes_only(input_file: str, output_file: str) -> bool:
    """
    Load JSON file, fill empty frame bytes only, and save the result.

    Args:
        input_file: Path to input JSON file
        output_file: Path to output JSON file

    Returns:
        True if successful, False otherwise
    """
    try:
        print(f"Loading JSON from: {input_file}")

        # Load the JSON data
        with open(input_file, "r", encoding="utf-8") as f:
            data = json.load(f)

        # Create frame byte filler and process
        print(f"\n{'='*80}")
        print("FRAME BYTES FILLING (EMPTY ONLY)")
        print(f"{'='*80}")

        frame_filler = FrameByteFiller(data)
        frame_results = frame_filler.fill_empty_frame_bytes()

        # Print frame bytes mutation summary
        frame_filler.print_mutation_summary()

        # Validate frame bytes results
        frame_validation = frame_filler.validate_frame_bytes()
        print(f"\nFrame Bytes Validation Results:")
        print("-" * 30)
        status = "✓" if frame_validation["all_frame_bytes_valid"] else "✗"
        print(f"  {status} all_frame_bytes_valid")

        if frame_validation["validation_errors"]:
            print(
                f"  Found {len(frame_validation['validation_errors'])} validation errors"
            )
            for error in frame_validation["validation_errors"]:
                print(f"    - {error}")

        # Save the refactored data
        print(f"\nSaving refactored data to: {output_file}")
        with open(output_file, "w", encoding="utf-8") as f:
            json.dump(frame_results["refactored_data"], f, indent=2, ensure_ascii=False)

        # Print final summary
        print(f"\n{'='*80}")
        print("FRAME BYTES FILLING COMPLETED")
        print(f"{'='*80}")
        print(f"Frame bytes commands processed: {frame_results['commands_processed']}")
        print(f"Frame bytes commands filled: {frame_results['commands_filled']}")
        print(f"Frame bytes mutations: {len(frame_results['mutations'])}")
        print(
            f"Frame bytes validation passed: {'✓' if frame_validation['all_frame_bytes_valid'] else '✗'}"
        )

        return frame_validation["all_frame_bytes_valid"]

    except Exception as e:
        print(f"Error processing {input_file}: {str(e)}")
        traceback.print_exc()
        return False


def refactor_comparison_only(input_file: str, output_file: str) -> bool:
    """
    Load JSON file, refactor comparison violations only, and save the result.

    Args:
        input_file: Path to input JSON file
        output_file: Path to output JSON file

    Returns:
        True if successful, False otherwise
    """
    try:
        print(f"Loading JSON from: {input_file}")

        # Load the JSON data
        with open(input_file, "r", encoding="utf-8") as f:
            data = json.load(f)

        # Create comparison refactor and process
        print(f"\n{'='*80}")
        print("COMPARISON COMMAND REFACTORING ONLY")
        print(f"{'='*80}")

        comparison_refactor = ComparisonCommandRefactor(data)
        comparison_results = comparison_refactor.refactor_all_comparison_violations()

        # Print comparison mutation summary
        comparison_refactor.print_mutation_summary()

        # Validate comparison results
        comparison_validation = comparison_refactor.validate_comparison_rules()
        print(f"\nComparison Validation Results:")
        print("-" * 30)
        status = "✓" if comparison_validation["all_comparisons_valid"] else "✗"
        print(f"  {status} all_comparisons_valid")
        print(
            f"  Found {comparison_validation['violations_count']} remaining violations"
        )

        if comparison_validation["violations"]:
            print(f"\nRemaining Validation Issues:")
            for violation in comparison_validation["violations"]:
                print(f"  - {violation['type']}: {violation['issue']}")

        # Save the refactored data
        print(f"\nSaving refactored data to: {output_file}")
        with open(output_file, "w", encoding="utf-8") as f:
            json.dump(
                comparison_results["refactored_data"], f, indent=2, ensure_ascii=False
            )

        # Print final summary
        print(f"\n{'='*80}")
        print("COMPARISON REFACTORING COMPLETED")
        print(f"{'='*80}")
        print(f"Comparison violations found: {comparison_results['violations_found']}")
        print(
            f"Comparison violations fixed: {comparison_results['violations_refactored']}"
        )
        print(f"Comparison mutations: {len(comparison_results['mutations'])}")
        print(
            f"Comparison validation passed: {'✓' if comparison_validation['all_comparisons_valid'] else '✗'}"
        )

        return comparison_validation["all_comparisons_valid"]

    except Exception as e:
        print(f"Error processing {input_file}: {str(e)}")
        traceback.print_exc()
        return False


def main():
    """Main function with command-line argument support"""
    parser = argparse.ArgumentParser(
        description="Detect and split steps with multiple store variables in JSON flow files"
    )
    parser.add_argument("input", nargs="?", help="Input JSON file path")
    parser.add_argument("output", nargs="?", help="Output JSON file path")
    parser.add_argument("--test", action="store_true", help="Run with test files")
    parser.add_argument(
        "--comparison-only",
        action="store_true",
        help="Only run comparison command refactoring (skip multiple store splitting)",
    )
    parser.add_argument(
        "--frame-bytes-only",
        action="store_true",
        help="Only fill empty frame_bytes for write commands (skip other refactoring)",
    )

    args = parser.parse_args()

    # Process files if input and output are provided
    if args.input and args.output:
        print(f"\n{'='*80}")
        print(f"PROCESSING: {args.input} -> {args.output}")
        print(f"{'='*80}")

        if args.comparison_only:
            refactor_comparison_only(args.input, args.output)
        elif args.frame_bytes_only:
            fill_frame_bytes_only(args.input, args.output)
        else:
            load_and_split_json(args.input, args.output)
        return

    if args.test:
        # Run with predefined test cases
        test_cases = [
            # {
            #     "input": "output\\adjusted_suspension_adjust_split.json",
            #     "output": "output\\adjusted_suspension_adjust_split_fill.json",
            # },
            # {
            #     "input": "output\\adjusted_cabin_refactored.json",
            #     "output": "adjusted_cabin_refactored_split.json",
            # },
            {
                "input": "desoot_refactored.json",
                "output": "output\\desoot_fill.json",
            },
            # {
            #     "input": "example\\small_leak.json",
            #     "output": "output\\small_leak_fill.json",
            # },
        ]

        print("Running test cases...")
        for i, test_case in enumerate(test_cases, 1):
            print(f"\n{'='*80}")
            print(f"TEST CASE {i}: {test_case['input']}")
            print(f"{'='*80}")
            # Actually process the test case files
            load_and_split_json(test_case["input"], test_case["output"])
        return

    # No valid arguments provided, show usage
    print("Multiple Store Variable Detector and Comparison Command Refactor")
    print("=" * 60)
    print()
    print("Usage:")
    print("  python multiple_store_splitter.py input.json output.json")
    print(
        "  python multiple_store_splitter.py input.json output.json --comparison-only"
    )
    print(
        "  python multiple_store_splitter.py input.json output.json --frame-bytes-only"
    )
    print("  python multiple_store_splitter.py --test")
    print()
    print("This tool performs three types of refactoring:")
    print("1. Detects steps with multiple variables in store_as fields")
    print("   and splits them into separate steps for cleaner flow logic.")
    print("2. Refactors comparison commands to ensure variables used in")
    print("   comparisons have exactly one item with matching store_as.")
    print("3. Detects and fills empty frame_bytes for CAN write commands")
    print("   based on xmit_definitions and prompt.md specification.")
    print()
    print("Options:")
    print("  --comparison-only   Only run comparison command refactoring")
    print("                      (skip multiple store splitting and frame bytes)")
    print("  --frame-bytes-only  Only fill empty frame_bytes for write commands")
    print("                      (skip other refactoring operations)")
    print("  --test             Run with predefined test cases")
    print()
    print("Examples:")
    print("  python multiple_store_splitter.py adjusted_force.json data_split.json")
    print(
        "  python multiple_store_splitter.py input.json output.json --comparison-only"
    )
    print(
        "  python multiple_store_splitter.py input.json output.json --frame-bytes-only"
    )
    print("  python multiple_store_splitter.py --test")


if __name__ == "__main__":
    main()
