import json
import copy
import re
from typing import Dict, List, Any, Set, Tuple, Optional


class LivedataAnalyzer:
    """Analyzes livedata patterns to determine appropriate refactoring strategy"""

    def __init__(self, flow_data: List[Dict[str, Any]]):
        self.flow = flow_data
        self.by_id = {step["id"]: step for step in flow_data}
        self.build_edges()

    def build_edges(self):
        """Build inbound and outbound edge mappings"""
        self.inbound_edges = {}
        self.outbound_edges = {}

        for step in self.flow:
            step_id = step["id"]
            self.inbound_edges[step_id] = set()
            self.outbound_edges[step_id] = set()

        for step in self.flow:
            step_id = step["id"]
            targets = self._extract_targets(step)

            for target in targets:
                if target in self.by_id:
                    self.outbound_edges[step_id].add(target)
                    self.inbound_edges[target].add(step_id)

    def _extract_targets(self, step: Dict[str, Any]) -> Set[str]:
        """Extract all target step IDs from a step"""
        targets = set()

        # Check common target fields
        for field in [
            "if_true_goto",
            "if_false_goto",
            "true_target",
            "false_target",
            "target",
        ]:
            if field in step and step[field]:
                targets.add(step[field])

        return targets

    def is_summary_table(self, livedata_step: Dict[str, Any]) -> bool:
        """
        Detect if a livedata step is a summary table that should NOT be split.

        Heuristics based on prompt.md analysis:
        1. References many "from" sources (more than 2)
        2. Immediately preceded by table-building JavaScript and/or Delay
        3. Next step is a loop back (goto to an earlier id)
        4. Message is generic constant (not scenario-specific variable)
        """
        step_id = livedata_step["id"]

        # Check 1: Fan-in size (how many "from" sources)
        from_sources = set()
        livedata_show = livedata_step.get("livedata_show", [])

        for show_config in livedata_show:
            if "from" in show_config:
                from_sources.add(show_config["from"])

        # If more than 2 sources, likely a summary table
        if len(from_sources) > 2:
            return True

        # Check 2: Preceded by table-building JavaScript or multiple delays
        preceding_steps = self._get_preceding_steps(step_id, depth=3)
        has_table_building = False
        delay_count = 0

        for prev_step in preceding_steps:
            if prev_step.get("action") == "javascript":
                # Check if it's building table data
                expressions = prev_step.get("Javascript Expression", [])
                store_as = prev_step.get("store_as", "")
                if (
                    any("table" in str(expr).lower() for expr in expressions)
                    or "tabledata" in store_as.lower()
                ):
                    has_table_building = True

            elif prev_step.get("action") == "delay_ms":
                delay_count += 1

        # Check 3: Next step is a loop back
        next_steps = list(self.outbound_edges.get(step_id, set()))
        has_loop_back = False

        for next_step_id in next_steps:
            next_step = self.by_id.get(next_step_id)
            if next_step and next_step.get("action") == "goto":
                target = next_step.get("target")
                if target and self._is_loop_back(step_id, target):
                    has_loop_back = True
                    break

        # Check 4: Message is generic constant
        message = livedata_step.get("message", "")
        is_generic_message = (
            isinstance(message, str)
            and not message.startswith("$")
            and message in ["Test Data", "Results", "Data", "Table"]
        )

        # Summary table indicators
        summary_indicators = 0
        if len(from_sources) > 2:
            summary_indicators += 2  # Strong indicator
        if has_table_building:
            summary_indicators += 1
        if delay_count > 1:
            summary_indicators += 1
        if has_loop_back:
            summary_indicators += 2  # Strong indicator
        if is_generic_message:
            summary_indicators += 1

        return summary_indicators >= 3

    def is_scenario_table(self, livedata_step: Dict[str, Any]) -> bool:
        """
        Detect if a livedata step is a scenario table that CAN be split.

        Characteristics:
        1. Small fan-in (1-2 sources)
        2. Message uses scenario-specific variables (e.g., $ResultMessage)
        3. Typically ends scenario (leads to "end" action)
        4. Fed by explicit goto from alternate paths
        """
        step_id = livedata_step["id"]

        # Check fan-in size
        from_sources = set()
        livedata_show = livedata_step.get("livedata_show", [])

        for show_config in livedata_show:
            if "from" in show_config:
                from_sources.add(show_config["from"])

        if len(from_sources) > 2:
            return False  # Too many sources for a scenario table

        # Check message for scenario-specific variables
        message = livedata_step.get("message", "")
        has_scenario_variable = isinstance(message, str) and message.startswith("$")

        # Check if it typically ends the scenario
        next_steps = list(self.outbound_edges.get(step_id, set()))
        ends_scenario = any(
            self.by_id.get(next_id, {}).get("action") == "end" for next_id in next_steps
        )

        # Check if fed by explicit gotos (common pattern for scenario tables)
        inbound_steps = list(self.inbound_edges.get(step_id, set()))
        has_explicit_goto = any(
            self.by_id.get(prev_id, {}).get("action") == "goto"
            for prev_id in inbound_steps
        )

        scenario_indicators = 0
        if len(from_sources) <= 2:
            scenario_indicators += 1
        if has_scenario_variable:
            scenario_indicators += 2  # Strong indicator
        if ends_scenario:
            scenario_indicators += 1
        if has_explicit_goto:
            scenario_indicators += 1

        return scenario_indicators >= 2

    def _get_preceding_steps(
        self, step_id: str, depth: int = 2
    ) -> List[Dict[str, Any]]:
        """Get preceding steps up to specified depth"""
        preceding = []
        visited = set()

        def collect_preceding(current_id: str, current_depth: int):
            if current_depth >= depth or current_id in visited:
                return
            visited.add(current_id)

            for prev_id in self.inbound_edges.get(current_id, set()):
                if prev_id in self.by_id:
                    preceding.append(self.by_id[prev_id])
                    collect_preceding(prev_id, current_depth + 1)

        collect_preceding(step_id, 0)
        return preceding

    def _is_loop_back(self, from_step_id: str, to_step_id: str) -> bool:
        """Check if target step ID represents a loop back (earlier in flow)"""
        try:
            from_index = next(
                i for i, step in enumerate(self.flow) if step["id"] == from_step_id
            )
            to_index = next(
                i for i, step in enumerate(self.flow) if step["id"] == to_step_id
            )
            return to_index < from_index  # Loop back if target is earlier
        except StopIteration:
            return False

    def should_split_livedata(self, livedata_step: Dict[str, Any]) -> bool:
        """
        Main method to determine if a livedata step should be split into scenarios.

        Returns:
            True: Can be split (scenario table)
            False: Should NOT be split (summary table or other)
        """
        if not livedata_step.get("action") == "livedata":
            return False

        # If it's clearly a summary table, don't split
        if self.is_summary_table(livedata_step):
            return False

        # If it's clearly a scenario table, can split
        if self.is_scenario_table(livedata_step):
            return True

        # Default: be conservative, don't split unless clearly a scenario table
        return False

    def get_proper_next_step(
        self, read_step_id: str, original_livedata_step: Dict[str, Any]
    ) -> Optional[str]:
        """
        Get the proper next step for a scenario-specific livedata.

        For split livedata, determine the proper continuation based on the original livedata's flow.
        This should typically be an "end" action for scenario tables.
        """
        if not read_step_id or read_step_id not in self.by_id:
            return None

        # For scenario tables, the proper next step should typically be "end"
        # since they represent the conclusion of a specific scenario path
        original_livedata_id = original_livedata_step.get("id")

        # Check what follows the original livedata step
        original_next_steps = list(self.outbound_edges.get(original_livedata_id, set()))

        # If the original livedata leads to an "end" action, that's the proper continuation
        for next_step_id in original_next_steps:
            next_step = self.by_id.get(next_step_id)
            if next_step and next_step.get("action") == "end":
                return next_step_id

        # If no direct "end" found, look for goto->end patterns
        for next_step_id in original_next_steps:
            next_step = self.by_id.get(next_step_id)
            if next_step and next_step.get("action") == "goto":
                goto_target = next_step.get("target")
                if goto_target and goto_target in self.by_id:
                    target_step = self.by_id[goto_target]
                    if target_step.get("action") == "end":
                        return goto_target

        # If no explicit edges found, check for sequential flow continuation
        # Find the original livedata step's position in the flow
        for i, step in enumerate(self.flow):
            if step.get("id") == original_livedata_id:
                # Check if the next step in sequence exists and is an "end" step
                if i + 1 < len(self.flow):
                    next_step = self.flow[i + 1]
                    if next_step.get("action") == "end":
                        return next_step.get("id")
                break

        return None

    def analyze_flow_patterns(self) -> Dict[str, Any]:
        """Analyze the entire flow for livedata patterns"""
        analysis = {
            "livedata_steps": [],
            "summary_tables": [],
            "scenario_tables": [],
            "recommendations": [],
        }

        for step in self.flow:
            if step.get("action") == "livedata":
                step_analysis = {
                    "id": step["id"],
                    "title": step.get("title", ""),
                    "is_summary": self.is_summary_table(step),
                    "is_scenario": self.is_scenario_table(step),
                    "should_split": self.should_split_livedata(step),
                }

                analysis["livedata_steps"].append(step_analysis)

                if step_analysis["is_summary"]:
                    analysis["summary_tables"].append(step["id"])
                    analysis["recommendations"].append(
                        f"Keep {step['id']} as single summary table - do not split"
                    )

                elif step_analysis["is_scenario"]:
                    analysis["scenario_tables"].append(step["id"])
                    analysis["recommendations"].append(
                        f"Can split {step['id']} into per-scenario tables"
                    )

        return analysis


class FlowCleaner:
    """Refactors UI flow JSON for cleaner, scenario-per-screen logic"""

    def __init__(self, json_data: Dict[str, Any]):
        self.data = json_data
        self.flow = json_data.get("flow", [])
        self.by_id = {}
        self.inbound_edges = {}
        self.outbound_edges = {}
        self.scenarios = []
        self.livedata_analyzer = None  # Will be initialized after building flow graph
        self._build_flow_graph()

    def _build_flow_graph(self):
        """Build the flow graph with inbound and outbound edges"""
        # Create by_id mapping
        for step in self.flow:
            self.by_id[step["id"]] = step
            self.inbound_edges[step["id"]] = set()
            self.outbound_edges[step["id"]] = set()

        # Build edge mappings
        for step in self.flow:
            step_id = step["id"]

            # Direct target
            if "target" in step:
                target = step["target"]
                self.outbound_edges[step_id].add(target)
                if target in self.inbound_edges:
                    self.inbound_edges[target].add(step_id)

            # Branch targets
            if step.get("action") == "branch":
                if "if_true_goto" in step:
                    target = step["if_true_goto"]
                    self.outbound_edges[step_id].add(target)
                    if target in self.inbound_edges:
                        self.inbound_edges[target].add(step_id)
                if "if_false_goto" in step:
                    target = step["if_false_goto"]
                    self.outbound_edges[step_id].add(target)
                    if target in self.inbound_edges:
                        self.inbound_edges[target].add(step_id)

                # Handle branches array format
                if "branches" in step:
                    for branch in step["branches"]:
                        if "target" in branch:
                            target = branch["target"]
                            self.outbound_edges[step_id].add(target)
                            if target in self.inbound_edges:
                                self.inbound_edges[target].add(step_id)

            # Button targets
            if "buttons" in step:
                for button in step["buttons"]:
                    if "target" in button:
                        target = button["target"]
                        self.outbound_edges[step_id].add(target)
                        if target in self.inbound_edges:
                            self.inbound_edges[target].add(step_id)

            # Implicit next-by-order (linear flow)
            step_idx = self.flow.index(step)
            if step_idx < len(self.flow) - 1:
                next_step = self.flow[step_idx + 1]
                # Only add implicit edge if no explicit targets exist
                if not self.outbound_edges[step_id] and step.get("action") not in [
                    "end",
                    "branch",
                ]:
                    self.outbound_edges[step_id].add(next_step["id"])
                    self.inbound_edges[next_step["id"]].add(step_id)

        # Initialize livedata analyzer after building the graph
        self.livedata_analyzer = LivedataAnalyzer(self.flow)

    def find_read_steps(self) -> List[Dict[str, Any]]:
        """Find all READ steps that produce result items"""
        read_steps = []
        for step in self.flow:
            if (
                step.get("action") == "read"
                and step.get("items")
                and len(step.get("items", [])) > 0
            ):
                read_steps.append(step)
        return read_steps

    def find_livedata_steps(self) -> List[Dict[str, Any]]:
        """Find all livedata action steps"""
        return [step for step in self.flow if step.get("action") == "livedata"]

    def detect_scenarios(self) -> List[Dict[str, Any]]:
        """Detect scenarios based on READ->livedata relationships, with enhanced livedata analysis"""
        scenarios = []
        read_steps = self.find_read_steps()

        print(f"Found {len(read_steps)} READ steps")

        for read_step in read_steps:
            # Find the nearest livedata that uses items from this READ step
            prototype_livedata = self._find_prototype_livedata(read_step)

            if prototype_livedata:
                # *** KEY ENHANCEMENT: Check if this livedata should be split ***
                if not self.livedata_analyzer.should_split_livedata(prototype_livedata):
                    print(
                        f"Skipping scenario creation for {read_step['id']} -> {prototype_livedata['id']} (summary table - should not be split)"
                    )
                    continue

                print(
                    f"Creating scenario for {read_step['id']} -> {prototype_livedata['id']} (scenario table - can be split)"
                )

                # Discover the continuation after this livedata
                continuation = self._discover_prototype_continuation(prototype_livedata)

                scenario = {
                    "read_step": read_step,
                    "prototype_livedata": prototype_livedata,
                    "continuation": continuation,
                    "name": self._generate_scenario_name(read_step),
                }
                scenarios.append(scenario)

        self.scenarios = scenarios
        print(f"Detected {len(scenarios)} scenarios for refactoring")
        return scenarios

    def _find_prototype_livedata(
        self, read_step: Dict[str, Any]
    ) -> Optional[Dict[str, Any]]:
        """Find the nearest livedata that references items from this READ step"""
        read_step_id = read_step["id"]

        # Look for livedata steps that reference this read step
        for step in self.flow:
            if step.get("action") == "livedata" and "livedata_show" in step:
                for show_config in step["livedata_show"]:
                    if show_config.get("from") == read_step_id:
                        return step
        return None

    def _discover_prototype_continuation(
        self, livedata_step: Dict[str, Any]
    ) -> List[Dict[str, Any]]:
        """Discover the full continuation sequence after a livedata step"""
        continuation = []
        visited = set()

        def traverse_continuation(step_id: str):
            if step_id in visited or step_id not in self.by_id:
                return

            visited.add(step_id)
            step = self.by_id[step_id]

            # Stop at End
            if step.get("action") == "end":
                continuation.append(step)
                return

            # Stop at section boundaries (nodes with multiple external predecessors)
            if len(self.inbound_edges.get(step_id, set())) > 1:
                # Check if predecessors are from outside the current continuation
                external_predecessors = self.inbound_edges[step_id] - visited
                if external_predecessors:
                    return  # Don't clone past boundary

            continuation.append(step)

            # Follow outbound edges
            for target in self.outbound_edges.get(step_id, set()):
                traverse_continuation(target)

        # Start traversal from targets of the livedata step
        for target in self.outbound_edges.get(livedata_step["id"], set()):
            traverse_continuation(target)

        return continuation

    def _generate_scenario_name(self, read_step: Dict[str, Any]) -> str:
        """Generate a descriptive name for the scenario"""
        step_id = read_step.get("id", "")
        title = read_step.get("title", "")

        # Extract meaningful parts from title or ID
        if title:
            return f"Scenario_{step_id}_{title.replace(' ', '_')}"
        return f"Scenario_{step_id}"

    def decompose_or_conditions(self) -> Dict[str, Any]:
        """Decompose complex OR conditions into chains of simple equality checks (v3)"""
        new_flow = []
        mutations = []
        decomposed_mapping = {}  # original_id -> first_step_in_chain_id

        for step in self.flow:
            if (
                step.get("action") == "branch"
                and "condition" in step
                and (
                    "||" in step["condition"]
                    or self._is_complex_condition(step["condition"])
                )
            ):

                # Parse complex condition
                condition = step["condition"]

                # Check if it's a complex AND/OR combination
                if self._is_complex_and_or_condition(condition):
                    chain_steps = self._create_complex_condition_chain(step, condition)
                else:
                    # Handle simple OR conditions as before
                    or_parts = [part.strip() for part in condition.split("||")]
                    chain_steps = self._create_condition_chain(step, or_parts)

                new_flow.extend(chain_steps)

                # Store mapping for later reference updates
                if chain_steps:
                    decomposed_mapping[step["id"]] = chain_steps[0]["id"]

                mutations.append(
                    (
                        "decomposed_complex",
                        step["id"],
                        f"Split into {len(chain_steps)} steps",
                    )
                )
            else:
                new_flow.append(step)

        # Update references to decomposed steps
        for step in new_flow:
            # Update direct targets
            if "target" in step and step["target"] in decomposed_mapping:
                old_target = step["target"]
                step["target"] = decomposed_mapping[old_target]
                mutations.append(
                    (
                        "updated_decomposed_ref",
                        step["id"],
                        f"target: {old_target} -> {step['target']}",
                    )
                )

            # Update branch targets
            if "if_true_goto" in step and step["if_true_goto"] in decomposed_mapping:
                old_target = step["if_true_goto"]
                step["if_true_goto"] = decomposed_mapping[old_target]
                mutations.append(
                    (
                        "updated_decomposed_ref",
                        step["id"],
                        f"if_true_goto: {old_target} -> {step['if_true_goto']}",
                    )
                )

            if "if_false_goto" in step and step["if_false_goto"] in decomposed_mapping:
                old_target = step["if_false_goto"]
                step["if_false_goto"] = decomposed_mapping[old_target]
                mutations.append(
                    (
                        "updated_decomposed_ref",
                        step["id"],
                        f"if_false_goto: {old_target} -> {step['if_false_goto']}",
                    )
                )

            # Update button targets
            if "buttons" in step:
                for button in step["buttons"]:
                    if "target" in button and button["target"] in decomposed_mapping:
                        old_target = button["target"]
                        button["target"] = decomposed_mapping[old_target]
                        mutations.append(
                            (
                                "updated_decomposed_ref",
                                step["id"],
                                f"button: {old_target} -> {button['target']}",
                            )
                        )

        # Update flow and rebuild graph
        self.flow = new_flow
        self._build_flow_graph()

        return {"mutations": mutations}

    def _create_condition_chain(
        self, original_step: Dict[str, Any], or_parts: List[str]
    ) -> List[Dict[str, Any]]:
        """Create a chain of simple equality check steps"""
        chain_steps = []
        base_id = original_step["id"]
        pass_target = original_step.get(
            "if_true_goto", original_step.get("true_target")
        )
        fail_target = original_step.get(
            "if_false_goto", original_step.get("false_target")
        )

        for i, condition_part in enumerate(or_parts):
            step_id = (
                f"{base_id}.{i+1}"
                if i > 0 or self._is_id_available(f"{base_id}.1")
                else base_id
            )
            next_step_id = f"{base_id}.{i+2}" if i < len(or_parts) - 1 else None

            new_step = copy.deepcopy(original_step)
            new_step["id"] = step_id
            new_step["condition"] = condition_part.strip()
            new_step["title"] = f"{original_step.get('title', 'Check')} • Check {i+1}"

            # Set targets
            if pass_target:
                new_step["if_true_goto"] = pass_target
                if "true_target" in new_step:
                    new_step["true_target"] = pass_target

            if next_step_id:
                new_step["if_false_goto"] = next_step_id
                if "false_target" in new_step:
                    new_step["false_target"] = next_step_id
            else:
                # Last step in chain
                new_step["if_false_goto"] = fail_target
                if "false_target" in new_step:
                    new_step["false_target"] = fail_target

            chain_steps.append(new_step)

        return chain_steps

    def _is_complex_condition(self, condition: str) -> bool:
        """Check if a condition is complex (contains && or || operators)"""
        return "&&" in condition or "||" in condition

    def _is_complex_and_or_condition(self, condition: str) -> bool:
        """Check if condition has both AND and OR operators in a complex pattern, or just AND/OR"""
        # Look for patterns like: (A && B) || (C && D) or just (A && B)
        return (
            (
                "&&" in condition
                and "||" in condition
                and "(" in condition
                and ")" in condition
            )
            or (
                "&&" in condition and "(" in condition and ")" in condition
            )  # Simple AND groups
            or ("||" in condition)  # Any OR condition
        )

    def _create_complex_condition_chain(
        self, original_step: Dict[str, Any], condition: str
    ) -> List[Dict[str, Any]]:
        """Create a chain of simple checks for complex AND/OR conditions"""
        # Parse the condition to extract OR groups and their AND components
        or_groups = self._parse_complex_condition(condition)

        chain_steps = []
        base_id = original_step["id"]
        pass_target = original_step.get(
            "if_true_goto", original_step.get("true_target")
        )
        fail_target = original_step.get(
            "if_false_goto", original_step.get("false_target")
        )

        total_steps = 0
        group_start_ids = {}

        # First pass: calculate step counts and starting IDs for each group
        for group_idx, or_group in enumerate(or_groups):
            group_start_ids[group_idx] = total_steps + 1
            total_steps += len(or_group)

        step_counter = 0

        for group_idx, or_group in enumerate(or_groups):
            is_last_group = group_idx == len(or_groups) - 1
            next_group_start_id = (
                group_start_ids.get(group_idx + 1) if not is_last_group else None
            )

            if len(or_group) == 1:
                # Simple condition in this OR group
                step_counter += 1
                step_id = (
                    f"{base_id}.{step_counter}"
                    if step_counter > 1 or not self._is_id_available(base_id)
                    else base_id
                )

                new_step = copy.deepcopy(original_step)
                new_step["id"] = step_id
                new_step["condition"] = or_group[0].strip()
                new_step["title"] = (
                    f"{original_step.get('title', 'Check')} • Group {group_idx + 1}"
                )

                # Set targets
                new_step["if_true_goto"] = pass_target
                if "true_target" in new_step:
                    new_step["true_target"] = pass_target

                if not is_last_group:
                    next_step_id = f"{base_id}.{next_group_start_id}"
                    new_step["if_false_goto"] = next_step_id
                    if "false_target" in new_step:
                        new_step["false_target"] = next_step_id
                else:
                    new_step["if_false_goto"] = fail_target
                    if "false_target" in new_step:
                        new_step["false_target"] = fail_target

                chain_steps.append(new_step)

            else:
                # Complex AND group - create chain for AND conditions
                for and_idx, and_condition in enumerate(or_group):
                    step_counter += 1
                    is_last_and_in_group = and_idx == len(or_group) - 1

                    step_id = (
                        f"{base_id}.{step_counter}"
                        if step_counter > 1 or not self._is_id_available(base_id)
                        else base_id
                    )

                    new_step = copy.deepcopy(original_step)
                    new_step["id"] = step_id
                    new_step["condition"] = and_condition.strip()
                    new_step["title"] = (
                        f"{original_step.get('title', 'Check')} • Group {group_idx + 1} AND {and_idx + 1}"
                    )

                    if is_last_and_in_group:
                        # Last AND condition in this group - if true, go to pass target
                        new_step["if_true_goto"] = pass_target
                        if "true_target" in new_step:
                            new_step["true_target"] = pass_target
                    else:
                        # Not last AND - if true, continue to next AND condition
                        next_step_id = f"{base_id}.{step_counter + 1}"
                        new_step["if_true_goto"] = next_step_id
                        if "true_target" in new_step:
                            new_step["true_target"] = next_step_id

                    # If false, go to next OR group or final fail
                    if not is_last_group:
                        next_group_step_id = f"{base_id}.{next_group_start_id}"
                        new_step["if_false_goto"] = next_group_step_id
                        if "false_target" in new_step:
                            new_step["false_target"] = next_group_step_id
                    else:
                        new_step["if_false_goto"] = fail_target
                        if "false_target" in new_step:
                            new_step["false_target"] = fail_target

                    chain_steps.append(new_step)

        return chain_steps

    def _parse_complex_condition(self, condition: str) -> List[List[str]]:
        """Parse complex condition into OR groups, each containing AND conditions"""
        condition = condition.strip()

        # Handle simple AND conditions without OR
        if "&&" in condition and "||" not in condition:
            # Simple AND group - split by &&
            and_parts = []
            paren_depth = 0
            current_and = ""

            i = 0
            while i < len(condition):
                char = condition[i]

                if char == "(":
                    paren_depth += 1
                    current_and += char
                elif char == ")":
                    paren_depth -= 1
                    current_and += char
                elif (
                    char == "&"
                    and i + 1 < len(condition)
                    and condition[i + 1] == "&"
                    and paren_depth == 0
                ):
                    # Found && at top level
                    and_parts.append(current_and.strip())
                    current_and = ""
                    i += 1  # Skip the second &
                else:
                    current_and += char

                i += 1

            if current_and.strip():
                and_parts.append(current_and.strip())

            return [and_parts]  # Single OR group with multiple AND conditions

        # Handle complex OR conditions
        or_parts = []
        paren_depth = 0
        current_part = ""

        i = 0
        while i < len(condition):
            char = condition[i]

            if char == "(":
                paren_depth += 1
                current_part += char
            elif char == ")":
                paren_depth -= 1
                current_part += char
            elif (
                char == "|"
                and i + 1 < len(condition)
                and condition[i + 1] == "|"
                and paren_depth == 0
            ):
                # Found || at top level
                or_parts.append(current_part.strip())
                current_part = ""
                i += 1  # Skip the second |
            else:
                current_part += char

            i += 1

        if current_part.strip():
            or_parts.append(current_part.strip())

        # Now parse each OR part into AND components
        or_groups = []
        for or_part in or_parts:
            or_part = or_part.strip()

            # Remove outer parentheses if present
            if or_part.startswith("(") and or_part.endswith(")"):
                or_part = or_part[1:-1].strip()

            # Split by && to get AND conditions
            and_parts = []
            paren_depth = 0
            current_and = ""

            i = 0
            while i < len(or_part):
                char = or_part[i]

                if char == "(":
                    paren_depth += 1
                    current_and += char
                elif char == ")":
                    paren_depth -= 1
                    current_and += char
                elif (
                    char == "&"
                    and i + 1 < len(or_part)
                    and or_part[i + 1] == "&"
                    and paren_depth == 0
                ):
                    # Found && at top level
                    and_parts.append(current_and.strip())
                    current_and = ""
                    i += 1  # Skip the second &
                else:
                    current_and += char

                i += 1

            if current_and.strip():
                and_parts.append(current_and.strip())

            or_groups.append(and_parts)

        return or_groups

    def _is_id_available(self, id_candidate: str) -> bool:
        """Check if an ID is available for use"""
        return id_candidate not in self.by_id

    def _generate_unique_id(self, base_id: str, suffix: str = "") -> str:
        """Generate a unique ID by incrementing numeric suffixes"""
        if suffix:
            candidate = f"{base_id}.{suffix}"
        else:
            candidate = f"{base_id}.1"

        counter = 1
        while candidate in self.by_id:
            if suffix:
                candidate = f"{base_id}.{suffix}.{counter}"
            else:
                candidate = f"{base_id}.{counter}"
            counter += 1

        return candidate

    def refactor_flow(self) -> Dict[str, Any]:
        """Main method to refactor the flow according to v2/v3 specifications with enhanced livedata checking"""
        mutations = []

        print("Starting enhanced flow refactoring...")

        # Step 0: Analyze livedata patterns
        livedata_analysis = self.livedata_analyzer.analyze_flow_patterns()
        print(
            f"Livedata analysis: {len(livedata_analysis['summary_tables'])} summary tables, {len(livedata_analysis['scenario_tables'])} scenario tables"
        )

        for rec in livedata_analysis.get("recommendations", []):
            print(f"  - {rec}")

        # Step 0.5: Flatten sub_step containers (based on prompt.md pattern)
        print("Flattening sub_step containers...")
        container_mutations = self.flatten_sub_step_containers()
        mutations.extend(container_mutations)
        print(f"Applied {len(container_mutations)} container flattening mutations")

        # Step 1: Decompose OR conditions (v3)
        or_mutations = self.decompose_or_conditions()
        mutations.extend(or_mutations.get("mutations", []))

        # Step 2: Detect scenarios (with livedata filtering)
        scenarios = self.detect_scenarios()

        # Step 3: Create scenario-specific livedata and continuations
        for scenario in scenarios:
            scenario_mutations = self._refactor_scenario(scenario)
            mutations.extend(scenario_mutations)

        # Step 4: Remove buggy goto steps that loop single-zone to dual-zone
        goto_mutations = self._remove_buggy_goto_steps()
        mutations.extend(goto_mutations)

        # Step 5: Remove original mixed livedata steps and update navigation ONLY for scenario tables
        removal_mutations = (
            self._remove_original_scenario_livedata_and_update_navigation(scenarios)
        )
        mutations.extend(removal_mutations)

        # Step 6: Rebuild graph and validate the refactored flow
        self._build_flow_graph()
        validation_results = self._validate_flow()

        return {
            "refactored_data": copy.deepcopy(self.data),
            "mutations": mutations,
            "validation": validation_results,
            "livedata_analysis": livedata_analysis,
        }

    def _refactor_scenario(
        self, scenario: Dict[str, Any]
    ) -> List[Tuple[str, str, str]]:
        """Refactor a single scenario to have its own livedata and continuation with enhanced navigation"""
        mutations = []
        read_step = scenario["read_step"]
        prototype_livedata = scenario["prototype_livedata"]
        continuation = scenario["continuation"]

        # Create scenario-specific livedata
        scenario_livedata_id = self._generate_unique_id(f"{read_step['id']}_livedata")
        scenario_livedata = copy.deepcopy(prototype_livedata)
        scenario_livedata["id"] = scenario_livedata_id

        # Clean livedata_show to only use items from this scenario's READ step
        scenario_livedata["livedata_show"] = [
            {
                "from": read_step["id"],
                "items": copy.deepcopy(read_step.get("items", [])),
            }
        ]

        # Update title to indicate scenario
        if "title" in scenario_livedata:
            scenario_livedata["title"] = (
                f"{scenario_livedata['title']} ({scenario['name']})"
            )

        # *** KEY FIX: Get proper next step from original livedata flow, not from read step ***
        proper_next_step = self.livedata_analyzer.get_proper_next_step(
            read_step["id"], prototype_livedata
        )

        # Find insertion point (after the READ step) and add scenario livedata
        read_index = next(
            i for i, step in enumerate(self.flow) if step["id"] == read_step["id"]
        )
        self.flow.insert(read_index + 1, scenario_livedata)

        # Create proper continuation step if there's a proper next step
        if proper_next_step and proper_next_step != scenario_livedata_id:
            # Check if the proper next step is an "end" action
            next_step = self.by_id.get(proper_next_step)
            if next_step and next_step.get("action") == "end":
                # Clone the end step with a scenario-specific ID
                scenario_end_id = self._generate_unique_id(
                    f"{scenario_livedata_id}_end"
                )
                scenario_end = copy.deepcopy(next_step)
                scenario_end["id"] = scenario_end_id

                # Insert the scenario-specific end step right after the livedata
                self.flow.insert(read_index + 2, scenario_end)

                mutations.append(
                    ("created_scenario_end", scenario_end_id, f"for {scenario['name']}")
                )
            else:
                # For non-end continuations, create a goto step
                goto_step_id = self._generate_unique_id(
                    f"{scenario_livedata_id}_continue"
                )
                goto_step = {
                    "id": goto_step_id,
                    "title": f"Continue after {scenario['name']}",
                    "action": "goto",
                    "target": proper_next_step,
                }

                # Insert goto step after the livedata
                self.flow.insert(read_index + 2, goto_step)

                mutations.append(
                    ("created_navigation", goto_step_id, f"to {proper_next_step}")
                )

        # For scenario tables, we typically don't need to clone continuations
        # as they should end after showing their data
        continuation = scenario.get("continuation", [])
        if continuation and proper_next_step:
            # Only clone continuation if it's not just a simple "end" action
            next_step = self.by_id.get(proper_next_step)
            if not (next_step and next_step.get("action") == "end"):
                cloned_continuation = self._clone_continuation(
                    continuation, scenario["name"]
                )
                insertion_index = read_index + 3  # After livedata and navigation/end
                for i, step in enumerate(cloned_continuation):
                    self.flow.insert(insertion_index + i, step)

                mutations.extend(
                    [
                        ("cloned_step", step["id"], f"for {scenario['name']}")
                        for step in cloned_continuation
                    ]
                )
                scenario["cloned_continuation"] = cloned_continuation

        # Store scenario info for later navigation updates
        scenario["scenario_livedata_id"] = scenario_livedata_id

        mutations.append(
            ("created_scenario_livedata", scenario_livedata_id, scenario["name"])
        )

        return mutations

    def _clone_continuation(
        self, continuation: List[Dict[str, Any]], scenario_name: str
    ) -> List[Dict[str, Any]]:
        """Clone continuation steps for a scenario with new unique IDs"""
        cloned_steps = []
        id_mapping = {}  # original_id -> cloned_id

        # First pass: create clones with new IDs
        for step in continuation:
            original_id = step["id"]
            cloned_id = self._generate_unique_id(
                f"{original_id}_{scenario_name.lower()}"
            )
            id_mapping[original_id] = cloned_id

            cloned_step = copy.deepcopy(step)
            cloned_step["id"] = cloned_id
            cloned_steps.append(cloned_step)

        # Second pass: rewire internal references
        for cloned_step in cloned_steps:
            self._rewire_step_targets(cloned_step, id_mapping)

        return cloned_steps

    def _remove_buggy_goto_steps(self) -> List[Tuple[str, str, str]]:
        """Remove goto steps that target livedata with mismatched data sources"""
        mutations = []

        # Find all READ steps and their data
        read_steps_data = {}
        for step in self.flow:
            if step.get("action") == "read" and "items" in step:
                read_steps_data[step["id"]] = {
                    "logical_ids": set(
                        item.get("logical_id")
                        for item in step.get("items", [])
                        if item.get("logical_id")
                    ),
                    "step": step,
                }

        # Find all livedata steps and their data sources
        livedata_steps_data = {}
        for step in self.flow:
            if step.get("action") == "livedata" and "livedata_show" in step:
                for show in step["livedata_show"]:
                    if "from" in show and "items" in show:
                        from_step = show["from"]
                        logical_ids = set(
                            item.get("logical_id")
                            for item in show["items"]
                            if item.get("logical_id")
                        )
                        if step["id"] not in livedata_steps_data:
                            livedata_steps_data[step["id"]] = {}
                        livedata_steps_data[step["id"]][from_step] = logical_ids

        # Find goto steps that target livedata with data mismatches
        buggy_gotos = []
        for step in self.flow:
            if step.get("action") == "goto" and "target" in step:
                target_id = step["target"]

                # Check if target is a livedata step
                if target_id in livedata_steps_data:
                    # Find the READ step that precedes this goto
                    current_read_step = self._find_preceding_read_step(step["id"])
                    if current_read_step and current_read_step in read_steps_data:
                        current_logical_ids = read_steps_data[current_read_step][
                            "logical_ids"
                        ]

                        # Check if the livedata displays data not from the current READ
                        livedata_sources = livedata_steps_data[target_id]
                        for from_step, livedata_logical_ids in livedata_sources.items():
                            # If livedata shows data from a different READ step
                            # or shows logical_ids not available in current READ step
                            if (
                                from_step != current_read_step
                                and not livedata_logical_ids.issubset(
                                    current_logical_ids
                                )
                            ):
                                buggy_gotos.append(step["id"])
                                mutations.append(
                                    (
                                        "removed_buggy_goto",
                                        step["id"],
                                        f"targets livedata {target_id} with mismatched data from {from_step}",
                                    )
                                )
                                break

        # Remove the buggy goto steps
        self.flow = [step for step in self.flow if step.get("id") not in buggy_gotos]

        return mutations

    def _find_preceding_read_step(self, step_id: str) -> Optional[str]:
        """Find the most recent READ step that precedes the given step in the flow"""
        step_index = None
        for i, step in enumerate(self.flow):
            if step.get("id") == step_id:
                step_index = i
                break

        if step_index is None:
            return None

        # Look backwards for the most recent READ step
        for i in range(step_index - 1, -1, -1):
            step = self.flow[i]
            if step.get("action") == "read" and "items" in step:
                return step["id"]

        return None

    def _rewire_step_targets(self, step: Dict[str, Any], id_mapping: Dict[str, str]):
        """Rewire a step's targets to point to cloned IDs where applicable"""
        # Direct target
        if "target" in step and step["target"] in id_mapping:
            step["target"] = id_mapping[step["target"]]

        # Branch targets
        if "if_true_goto" in step and step["if_true_goto"] in id_mapping:
            step["if_true_goto"] = id_mapping[step["if_true_goto"]]
        if "if_false_goto" in step and step["if_false_goto"] in id_mapping:
            step["if_false_goto"] = id_mapping[step["if_false_goto"]]
        if "true_target" in step and step["true_target"] in id_mapping:
            step["true_target"] = id_mapping[step["true_target"]]
        if "false_target" in step and step["false_target"] in id_mapping:
            step["false_target"] = id_mapping[step["false_target"]]

        # Branches array
        if "branches" in step:
            for branch in step["branches"]:
                if "target" in branch and branch["target"] in id_mapping:
                    branch["target"] = id_mapping[branch["target"]]

        # Button targets
        if "buttons" in step:
            for button in step["buttons"]:
                if "target" in button and button["target"] in id_mapping:
                    button["target"] = id_mapping[button["target"]]

    def _remove_original_scenario_livedata_and_update_navigation(
        self, scenarios: List[Dict[str, Any]]
    ) -> List[Tuple[str, str, str]]:
        """Remove original mixed livedata steps ONLY for scenario tables, keep summary tables intact"""
        mutations = []

        # Collect original livedata IDs that were split into scenarios (not summary tables)
        original_scenario_livedata_ids = set()
        for scenario in scenarios:
            original_livedata_id = scenario["prototype_livedata"]["id"]
            # Double-check this is a scenario table, not a summary table
            if self.livedata_analyzer.should_split_livedata(
                scenario["prototype_livedata"]
            ):
                original_scenario_livedata_ids.add(original_livedata_id)

        if not original_scenario_livedata_ids:
            print("No scenario livedata to remove (all were summary tables)")
            return mutations

        print(
            f"Removing {len(original_scenario_livedata_ids)} original scenario livedata steps: {original_scenario_livedata_ids}"
        )

        # Create mapping from original livedata to scenario-specific ones
        livedata_replacements = {}
        for scenario in scenarios:
            original_id = scenario["prototype_livedata"]["id"]
            scenario_id = scenario.get("scenario_livedata_id")
            read_step_id = scenario["read_step"]["id"]

            if original_id in original_scenario_livedata_ids and scenario_id:
                if original_id not in livedata_replacements:
                    livedata_replacements[original_id] = {}

                # Map this original livedata to the scenario livedata based on which READ step is referenced
                livedata_replacements[original_id][read_step_id] = scenario_id

        # Update all steps that reference the original mixed scenario livedata
        for step in self.flow:
            # Update direct targets
            if "target" in step and step["target"] in original_scenario_livedata_ids:
                # Need to determine which scenario this step should target
                # For now, use the first available replacement
                original_target = step["target"]
                if original_target in livedata_replacements:
                    # Pick the first scenario as default (this could be improved with more context analysis)
                    first_scenario = list(
                        livedata_replacements[original_target].values()
                    )[0]
                    step["target"] = first_scenario
                    mutations.append(
                        (
                            "updated_target",
                            step["id"],
                            f"target: {original_target} -> {first_scenario}",
                        )
                    )

            # Update branch targets
            if (
                "if_true_goto" in step
                and step["if_true_goto"] in original_scenario_livedata_ids
            ):
                original_target = step["if_true_goto"]
                if original_target in livedata_replacements:
                    first_scenario = list(
                        livedata_replacements[original_target].values()
                    )[0]
                    step["if_true_goto"] = first_scenario
                    mutations.append(
                        (
                            "updated_branch_target",
                            step["id"],
                            f"true: {original_target} -> {first_scenario}",
                        )
                    )

            if (
                "if_false_goto" in step
                and step["if_false_goto"] in original_scenario_livedata_ids
            ):
                original_target = step["if_false_goto"]
                if original_target in livedata_replacements:
                    first_scenario = list(
                        livedata_replacements[original_target].values()
                    )[0]
                    step["if_false_goto"] = first_scenario
                    mutations.append(
                        (
                            "updated_branch_target",
                            step["id"],
                            f"false: {original_target} -> {first_scenario}",
                        )
                    )

            # Update button targets
            if "buttons" in step:
                for button in step["buttons"]:
                    if (
                        "target" in button
                        and button["target"] in original_scenario_livedata_ids
                    ):
                        original_target = button["target"]
                        if original_target in livedata_replacements:
                            first_scenario = list(
                                livedata_replacements[original_target].values()
                            )[0]
                            button["target"] = first_scenario
                            mutations.append(
                                (
                                    "updated_button_target",
                                    step["id"],
                                    f"button: {original_target} -> {first_scenario}",
                                )
                            )

        # Remove ONLY the original scenario livedata steps, keep summary tables
        original_flow_length = len(self.flow)
        self.flow = [
            step
            for step in self.flow
            if not (
                step.get("action") == "livedata"
                and step["id"] in original_scenario_livedata_ids
            )
        ]

        removed_count = original_flow_length - len(self.flow)
        print(f"Removed {removed_count} scenario livedata steps")

        for removed_id in original_scenario_livedata_ids:
            mutations.append(
                (
                    "removed_scenario_livedata",
                    removed_id,
                    "replaced with scenario-specific versions",
                )
            )

        return mutations

    def _validate_flow(self) -> Dict[str, Any]:
        """Validate the refactored flow against the rules"""
        validation_results = {
            "isolation_check": self._check_isolation(),
            "reachability_check": self._check_reachability(),
            "dead_links_check": self._check_dead_links(),
            "mixed_sources_check": self._check_mixed_sources(),
        }

        validation_results["all_passed"] = all(validation_results.values())
        return validation_results

    def _check_isolation(self) -> bool:
        """Check that each scenario's livedata shows only its own READ items"""
        for step in self.flow:
            if step.get("action") == "livedata" and "livedata_show" in step:
                sources = set()
                for show_config in step["livedata_show"]:
                    sources.add(show_config.get("from"))

                # Each livedata should only reference one READ step
                if len(sources) > 1:
                    return False
        return True

    def _check_reachability(self) -> bool:
        """Check that all steps are reachable"""
        # Start from entry points and traverse
        visited = set()

        def traverse(step_id: str):
            if step_id in visited or step_id not in self.by_id:
                return
            visited.add(step_id)

            for target in self.outbound_edges.get(step_id, set()):
                traverse(target)

        # Find entry points (steps with no inbound edges or first step)
        entry_points = [
            step["id"]
            for step in self.flow
            if not self.inbound_edges.get(step["id"]) or step == self.flow[0]
        ]

        for entry in entry_points:
            traverse(entry)

        # All steps should be reachable
        all_step_ids = set(step["id"] for step in self.flow)
        return visited >= all_step_ids

    def _check_dead_links(self) -> bool:
        """Check for dead links (targets that don't exist)"""
        all_ids = set(step["id"] for step in self.flow)

        for step in self.flow:
            # Check all target references
            targets = []

            if "target" in step:
                targets.append(step["target"])
            if "if_true_goto" in step:
                targets.append(step["if_true_goto"])
            if "if_false_goto" in step:
                targets.append(step["if_false_goto"])
            if "true_target" in step:
                targets.append(step["true_target"])
            if "false_target" in step:
                targets.append(step["false_target"])

            if "branches" in step:
                for branch in step["branches"]:
                    if "target" in branch:
                        targets.append(branch["target"])

            if "buttons" in step:
                for button in step["buttons"]:
                    if "target" in button:
                        targets.append(button["target"])

            # Check if all targets exist
            for target in targets:
                if target and target not in all_ids:
                    return False

        return True

    def _check_mixed_sources(self) -> bool:
        """Check that no livedata mixes sources across scenarios"""
        return self._check_isolation()  # Same check

    def flatten_sub_step_containers(self) -> List[Tuple[str, str, str]]:
        """
        Flatten sub_step containers into top-level steps based on the pattern in prompt.md:

        1. Find steps with 'sub_step' arrays containing sub-steps
        2. Promote sub-steps to top-level with proper IDs (e.g., "12" -> "12_A", "12_B")
        3. Update references to the container in other steps
        4. Split livedata 'from' references to point to individual promoted steps
        5. Preserve all data and functionality while improving structure
        """
        mutations = []
        new_flow = []
        container_mapping = {}  # Maps old container ID to list of new step IDs

        for step in self.flow:
            if "sub_step" in step and isinstance(step["sub_step"], list):
                container_id = step["id"]
                container_title = step.get("title", "")
                container_on_no_response = step.get("on_no_response", {})

                # Generate IDs for promoted sub-steps
                promoted_steps = []
                sub_step_ids = []

                for i, sub_step in enumerate(step["sub_step"]):
                    if isinstance(sub_step, dict) and "sub_id" in sub_step:
                        # Use existing sub_id
                        new_id = sub_step["sub_id"]
                    else:
                        # Generate new ID based on container ID
                        new_id = f"{container_id}_{chr(65 + i)}"  # 12_A, 12_B, etc.

                    # Create promoted step with "id" as first field
                    promoted_step = {"id": new_id}  # Start with id as first field

                    # Copy all other fields from sub_step (except sub_id)
                    for key, value in sub_step.items():
                        if key != "sub_id":  # Skip sub_id field
                            promoted_step[key] = value

                    # Inherit container's on_no_response if sub-step doesn't have its own
                    if (
                        container_on_no_response
                        and "on_no_response" not in promoted_step
                    ):
                        promoted_step["on_no_response"] = (
                            container_on_no_response.copy()
                        )

                    promoted_steps.append(promoted_step)
                    sub_step_ids.append(new_id)

                # Add to new flow
                new_flow.extend(promoted_steps)

                # Track mapping for reference updates
                container_mapping[container_id] = sub_step_ids

                mutations.append(
                    (
                        "flatten_container",
                        f"Flattened container '{container_id}' into {len(promoted_steps)} top-level steps: {', '.join(sub_step_ids)}",
                        f"Promoted sub-steps to improve structure and enable proper referencing",
                    )
                )

            else:
                # Keep regular steps as-is
                new_flow.append(step)

        # Update the flow
        self.flow = new_flow
        self._build_flow_graph()  # Rebuild graph with new structure

        # Update references to flattened containers
        self._update_container_references(container_mapping, mutations)

        # Update livedata references
        self._update_livedata_container_references(container_mapping, mutations)

        return mutations

    def _update_container_references(
        self,
        container_mapping: Dict[str, List[str]],
        mutations: List[Tuple[str, str, str]],
    ):
        """Update goto/target references that point to flattened containers"""

        for step in self.flow:
            step_id = step["id"]
            updated_fields = []

            # Check various target fields
            target_fields = [
                "if_true_goto",
                "if_false_goto",
                "true_target",
                "false_target",
                "target",
            ]

            for field in target_fields:
                if field in step and step[field] in container_mapping:
                    old_target = step[field]
                    # Point to the first sub-step of the flattened container
                    new_target = container_mapping[old_target][0]
                    step[field] = new_target
                    updated_fields.append(f"{field}: {old_target} -> {new_target}")

            if updated_fields:
                mutations.append(
                    (
                        "update_references",
                        f"Updated step '{step_id}' references: {'; '.join(updated_fields)}",
                        f"Fixed references to point to promoted sub-steps instead of removed containers",
                    )
                )

    def _update_livedata_container_references(
        self,
        container_mapping: Dict[str, List[str]],
        mutations: List[Tuple[str, str, str]],
    ):
        """Update livedata 'from' references to split container sources into individual sub-step sources"""

        for step in self.flow:
            if step.get("action") == "livedata" and "livedata_show" in step:
                livedata_show = step["livedata_show"]
                new_livedata_show = []
                step_id = step["id"]

                for show_config in livedata_show:
                    if isinstance(show_config, dict) and "from" in show_config:
                        from_id = show_config["from"]

                        if from_id in container_mapping:
                            # Split the livedata_show entry for each promoted sub-step
                            sub_step_ids = container_mapping[from_id]
                            original_items = show_config.get("items", [])

                            # Group items by their source sub-step based on logical_id or other identifiers
                            items_by_substep = self._group_items_by_substep(
                                original_items, sub_step_ids
                            )

                            for sub_step_id in sub_step_ids:
                                if sub_step_id in items_by_substep:
                                    new_config = show_config.copy()
                                    new_config["from"] = sub_step_id
                                    new_config["items"] = items_by_substep[sub_step_id]
                                    new_livedata_show.append(new_config)

                            mutations.append(
                                (
                                    "split_livedata",
                                    f"Split livedata in step '{step_id}' from container '{from_id}' into {len(sub_step_ids)} source blocks",
                                    f"Improved livedata sourcing clarity by referencing individual read steps",
                                )
                            )

                        else:
                            # Keep original config if no container mapping
                            new_livedata_show.append(show_config)
                    else:
                        new_livedata_show.append(show_config)

                if new_livedata_show != livedata_show:
                    step["livedata_show"] = new_livedata_show

    def _group_items_by_substep(
        self, items: List[Dict[str, Any]], sub_step_ids: List[str]
    ) -> Dict[str, List[Dict[str, Any]]]:
        """
        Group livedata items by their source sub-step based on logical_id matching.
        This assumes items contain logical_id that corresponds to the sub-step's logical_id.
        """
        items_by_substep = {sub_id: [] for sub_id in sub_step_ids}

        # Create mapping of logical_ids to sub_step_ids
        logical_id_to_substep = {}
        for sub_step_id in sub_step_ids:
            sub_step = self.by_id.get(sub_step_id)
            if sub_step and "logical_id" in sub_step:
                logical_ids = str(sub_step["logical_id"]).split(",")
                for logical_id in logical_ids:
                    logical_id_to_substep[logical_id.strip()] = sub_step_id

        # Group items by matching logical_id
        for item in items:
            item_logical_id = str(item.get("logical_id", "")).strip()
            assigned = False

            # Try to match by logical_id
            if item_logical_id in logical_id_to_substep:
                target_substep = logical_id_to_substep[item_logical_id]
                items_by_substep[target_substep].append(item)
                assigned = True

            # Fallback: assign to first available sub-step if no logical_id match
            if not assigned and sub_step_ids:
                items_by_substep[sub_step_ids[0]].append(item)

        # Remove empty groups
        return {k: v for k, v in items_by_substep.items() if v}


def load_and_refactor_json(input_file: str, output_file: str):
    """Load JSON file, detect scenarios, and create refactored version with enhanced livedata analysis"""

    try:
        print(f"Loading {input_file}...")
        # Load JSON
        with open(input_file, "r", encoding="utf-8") as f:
            data = json.load(f)

        print("Creating flow cleaner with enhanced livedata analysis...")
        # Analyze and refactor
        cleaner = FlowCleaner(data)
        result = cleaner.refactor_flow()

        print(f"\nRefactoring completed with {len(result['mutations'])} mutations:")
        for op, id_val, detail in result["mutations"]:
            print(f"  {op}: {id_val} - {detail}")

        # Show livedata analysis results
        livedata_analysis = result.get("livedata_analysis", {})
        if livedata_analysis.get("recommendations"):
            print(f"\nLivedata Analysis Summary:")
            for rec in livedata_analysis["recommendations"]:
                print(f"  - {rec}")

        print(f"\nValidation results:")
        for check, passed in result["validation"].items():
            status = "✓" if passed else "✗"
            print(f"  {status} {check}")

        # Update the data with refactored flow
        cleaner.data["flow"] = cleaner.flow
        refactored_data = cleaner.data

        print(f"Saving refactored data to {output_file}...")
        # Save refactored JSON
        with open(output_file, "w", encoding="utf-8") as f:
            json.dump(refactored_data, f, indent=2, ensure_ascii=False)

        print(f"Refactored JSON saved to: {output_file}")

        return result["validation"]["all_passed"], refactored_data

    except Exception as e:
        print(f"Error: {str(e)}")
        import traceback

        traceback.print_exc()
        return False, None


def main():
    """Test both files to demonstrate the enhanced logic"""
    test_cases = [
        # {
        #     "input": "json\\actua_test.json",
        #     "output": "actua_test_refactored_enhanced.json",
        # },
        # {
        #     "input": "json\\adjusted_force.json",
        #     "output": "adjusted_force_refactored.json",
        # },
        # {
        #     "input": "adjusted_force_split.json",
        #     "output": "adjusted_force_refactored.json",
        # },
        {
            "input": "json\\desoot.json",
            "output": "desoot_refactored.json",
        },
    ]

    for test_case in test_cases:
        print(f"\n{'='*60}")
        print(f"Testing: {test_case['input']}")
        print(f"{'='*60}")

        success, refactored_data = load_and_refactor_json(
            test_case["input"], test_case["output"]
        )

        if success:
            print(f"✅ Successfully processed {test_case['input']}")
        else:
            print(f"⚠️ Processed {test_case['input']} with validation warnings")


def test_sub_step_flattening():
    """Dedicated test for sub_step container flattening functionality"""
    print("\n" + "=" * 60)
    print("TESTING SUB_STEP CONTAINER FLATTENING")
    print("=" * 60)

    input_file = "..\\json\\merged_flow_and_commands_adjusted_suspension.json"
    output_file = "..\\suspension_flattened_test.json"

    try:
        import json
        import os

        input_path = os.path.join(os.path.dirname(__file__), input_file)
        output_path = os.path.join(os.path.dirname(__file__), output_file)

        print(f"Loading {input_path}...")
        with open(input_path, "r", encoding="utf-8") as f:
            data = json.load(f)

        # Create cleaner and test only the sub_step flattening
        cleaner = FlowCleaner(data)

        print(f"Original flow has {len(cleaner.flow)} steps")

        # Find sub_step containers before flattening
        containers_before = [step for step in cleaner.flow if "sub_step" in step]
        print(f"Found {len(containers_before)} sub_step containers:")
        for container in containers_before:
            sub_steps = container.get("sub_step", [])
            print(f"  - Container '{container['id']}' has {len(sub_steps)} sub-steps")

        # Apply flattening
        mutations = cleaner.flatten_sub_step_containers()

        print(f"\nApplied {len(mutations)} mutations:")
        for mutation_type, description, reason in mutations:
            print(f"  [{mutation_type}] {description}")
            print(f"    Reason: {reason}")

        # Verify results
        containers_after = [step for step in cleaner.flow if "sub_step" in step]
        print(
            f"\nAfter flattening: {len(containers_after)} sub_step containers remaining"
        )
        print(f"Flow now has {len(cleaner.flow)} steps")

        # Check livedata updates
        livedata_steps = [
            step for step in cleaner.flow if step.get("action") == "livedata"
        ]
        print(f"Found {len(livedata_steps)} livedata steps")
        for step in livedata_steps:
            livedata_show = step.get("livedata_show", [])
            print(
                f"  - Step '{step['id']}' has {len(livedata_show)} livedata_show blocks"
            )
            for show in livedata_show:
                if "from" in show:
                    print(
                        f"    From: '{show['from']}' ({len(show.get('items', []))} items)"
                    )

        # Save result
        cleaner.data["flow"] = cleaner.flow
        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(cleaner.data, f, indent=2, ensure_ascii=False)

        print(f"\n✅ Test completed successfully!")
        print(f"Output saved to: {output_path}")

    except Exception as e:
        print(f"❌ Test failed: {str(e)}")
        import traceback

        traceback.print_exc()


if __name__ == "__main__":
    # Run both main tests and sub_step flattening test
    main()
    # test_sub_step_flattening()
