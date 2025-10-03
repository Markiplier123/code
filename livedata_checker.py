"""
Livedata Checker Module

This module provides logic to check for explicit "livedata" patterns before making insertions
in the JSON flow refactoring process. It distinguishes between:
1. Summary tables (single aggregator for many reads, should not be split)
2. Scenario tables (branch finalizers, can be split per scenario)

Based on the analysis in prompt.md
"""

from typing import Dict, List, Any, Set, Optional, Tuple
import copy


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

        For split livedata, inherit the "next" from the source read step, not the original table.
        This fixes the issue where summary tables have loop-back gotos that shouldn't be inherited.
        """
        if not read_step_id or read_step_id not in self.by_id:
            return None

        # Find what step naturally follows the read step
        read_step_index = next(
            (i for i, step in enumerate(self.flow) if step["id"] == read_step_id), -1
        )

        if read_step_index >= 0 and read_step_index + 1 < len(self.flow):
            next_step = self.flow[read_step_index + 1]
            return next_step["id"]

        # Fallback: check outbound edges from read step
        next_steps = list(self.outbound_edges.get(read_step_id, set()))
        if next_steps:
            return next_steps[0]  # Return first target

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


def test_livedata_checker():
    """Test the livedata checker with the provided JSON files"""
    import json
    import os

    # Test files based on the user's description
    test_files = [
        "d:\\Test\\Chrysler\\code\\actua_test.json",
        "d:\\Test\\Chrysler\\code\\json\\merged_flow_and_commands_adjusted_force.json",
    ]

    for file_path in test_files:
        if os.path.exists(file_path):
            print(f"\n=== Analyzing {os.path.basename(file_path)} ===")

            try:
                with open(file_path, "r", encoding="utf-8") as f:
                    data = json.load(f)

                flow = data.get("flow", [])
                analyzer = LivedataAnalyzer(flow)
                analysis = analyzer.analyze_flow_patterns()

                print(f"Total livedata steps: {len(analysis['livedata_steps'])}")
                print(f"Summary tables: {analysis['summary_tables']}")
                print(f"Scenario tables: {analysis['scenario_tables']}")
                print("\nRecommendations:")
                for rec in analysis["recommendations"]:
                    print(f"  - {rec}")

            except Exception as e:
                print(f"Error analyzing {file_path}: {e}")
        else:
            print(f"File not found: {file_path}")


if __name__ == "__main__":
    test_livedata_checker()
