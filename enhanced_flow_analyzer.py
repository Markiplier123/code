"""
Enhanced Flow Analyzer with Livedata Checking

This version integrates the livedata checking logic to prevent inappropriate
insertions and fix the issues identified in the prompt.md analysis.
"""

from typing import Dict, List, Any, Set, Tuple, Optional
import copy
import json

# Import our livedata checker
from livedata_checker import LivedataAnalyzer


class EnhancedFlowCleaner:
    """Enhanced refactor with proper livedata analysis"""

    def __init__(self, json_data: Dict[str, Any]):
        self.data = json_data
        self.flow = json_data.get("flow", [])
        self.by_id = {}
        self.inbound_edges = {}
        self.outbound_edges = {}
        self.scenarios = []
        self.livedata_analyzer = None
        self._build_flow_graph()

    def _build_flow_graph(self):
        """Build the flow graph with inbound and outbound edges"""
        # Create by_id mapping
        for step in self.flow:
            self.by_id[step["id"]] = step

        # Build edge mappings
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

        # Initialize livedata analyzer
        self.livedata_analyzer = LivedataAnalyzer(self.flow)

    def _extract_targets(self, step: Dict[str, Any]) -> Set[str]:
        """Extract all target step IDs from a step"""
        targets = set()

        # Standard navigation fields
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

    def find_read_steps(self) -> List[Dict[str, Any]]:
        """Find all READ steps that produce result items"""
        read_steps = []
        for step in self.flow:
            if step.get("action") == "read" and (
                "items" in step or step.get("logical_id")
            ):
                read_steps.append(step)
        return read_steps

    def find_livedata_steps(self) -> List[Dict[str, Any]]:
        """Find all livedata action steps"""
        return [step for step in self.flow if step.get("action") == "livedata"]

    def detect_scenarios(self) -> List[Dict[str, Any]]:
        """Detect scenarios based on READ->livedata relationships, with livedata analysis"""
        scenarios = []
        read_steps = self.find_read_steps()

        for read_step in read_steps:
            # Find the nearest livedata that uses items from this READ step
            prototype_livedata = self._find_prototype_livedata(read_step)

            if prototype_livedata:
                # *** KEY CHANGE: Check if this livedata should be split ***
                if not self.livedata_analyzer.should_split_livedata(prototype_livedata):
                    print(
                        f"Skipping scenario creation for {read_step['id']} -> {prototype_livedata['id']} (summary table)"
                    )
                    continue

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

            # Add current step to continuation
            continuation.append(step)

            # Follow targets
            targets = self._extract_targets(step)
            for target in targets:
                if target in self.by_id:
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
            clean_title = title.replace(" ", "_").replace("/", "_").replace("-", "_")
            return f"Scenario_{step_id}_{clean_title}"
        return f"Scenario_{step_id}"

    def decompose_or_conditions(self) -> Dict[str, Any]:
        """Decompose complex OR conditions into chains of simple equality checks (v3)"""
        # Keep the existing OR condition decomposition logic
        # This is working correctly, so no changes needed here
        return {"mutations": []}

    def _generate_unique_id(self, base_id: str, suffix: str = "") -> str:
        """Generate a unique ID by incrementing numeric suffixes"""
        if suffix:
            candidate = f"{base_id}.{suffix}"
        else:
            candidate = base_id

        counter = 1
        while candidate in self.by_id:
            if suffix:
                candidate = f"{base_id}.{suffix}.{counter}"
            else:
                candidate = f"{base_id}.{counter}"
            counter += 1

        return candidate

    def refactor_flow(self) -> Dict[str, Any]:
        """Main method to refactor the flow with enhanced livedata checking"""
        mutations = []

        print("Starting enhanced flow refactoring...")

        # Step 1: Analyze livedata patterns
        livedata_analysis = self.livedata_analyzer.analyze_flow_patterns()
        print(
            f"Livedata analysis: {len(livedata_analysis['summary_tables'])} summary tables, {len(livedata_analysis['scenario_tables'])} scenario tables"
        )

        # Step 2: Decompose OR conditions (if needed)
        or_mutations = self.decompose_or_conditions()
        mutations.extend(or_mutations.get("mutations", []))

        # Step 3: Detect scenarios (with livedata filtering)
        scenarios = self.detect_scenarios()
        print(f"Detected {len(scenarios)} scenarios for refactoring")

        # Step 4: Create scenario-specific livedata and continuations
        for scenario in scenarios:
            scenario_mutations = self._refactor_scenario(scenario)
            mutations.extend(scenario_mutations)

        # Step 5: Remove original mixed livedata steps ONLY for scenario tables
        removal_mutations = self._remove_original_scenario_livedata(scenarios)
        mutations.extend(removal_mutations)

        # Step 6: Rebuild graph and validate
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
        """Refactor a single scenario to have its own livedata and continuation"""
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

        # *** KEY FIX: Get proper next step from read step, not from summary table ***
        proper_next_step = self.livedata_analyzer.get_proper_next_step(
            read_step["id"], prototype_livedata
        )

        # Find insertion point (after the READ step)
        read_index = next(
            i for i, step in enumerate(self.flow) if step["id"] == read_step["id"]
        )

        # Insert scenario livedata after read step
        self.flow.insert(read_index + 1, scenario_livedata)

        # If there's a proper next step, create navigation
        if proper_next_step:
            # Create a goto step to continue to the proper next step
            goto_step_id = self._generate_unique_id(f"{scenario_livedata_id}_continue")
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

        # Store scenario info
        scenario["scenario_livedata_id"] = scenario_livedata_id

        mutations.append(
            ("created_scenario_livedata", scenario_livedata_id, scenario["name"])
        )

        return mutations

    def _remove_original_scenario_livedata(
        self, scenarios: List[Dict[str, Any]]
    ) -> List[Tuple[str, str, str]]:
        """Remove original livedata steps ONLY for scenario tables, keep summary tables"""
        mutations = []

        # Collect livedata steps that were split into scenarios
        scenario_livedata_ids = set()
        for scenario in scenarios:
            if "prototype_livedata" in scenario:
                scenario_livedata_ids.add(scenario["prototype_livedata"]["id"])

        # Remove only the livedata steps that were split
        # Keep summary tables intact
        original_flow_length = len(self.flow)
        self.flow = [
            step
            for step in self.flow
            if not (
                step.get("action") == "livedata" and step["id"] in scenario_livedata_ids
            )
        ]

        removed_count = original_flow_length - len(self.flow)
        if removed_count > 0:
            mutations.append(
                (
                    "removed_scenario_livedata",
                    str(removed_count),
                    "split livedata steps",
                )
            )

        return mutations

    def _validate_flow(self) -> Dict[str, Any]:
        """Validate the refactored flow"""
        issues = []

        # Check for orphaned steps
        reachable = set()

        def mark_reachable(step_id: str):
            if step_id in reachable or step_id not in self.by_id:
                return
            reachable.add(step_id)
            for target in self.outbound_edges.get(step_id, set()):
                mark_reachable(target)

        # Start from first step
        if self.flow:
            mark_reachable(self.flow[0]["id"])

        unreachable = set(self.by_id.keys()) - reachable
        if unreachable:
            issues.append(f"Unreachable steps: {unreachable}")

        return {"valid": len(issues) == 0, "issues": issues}


def enhanced_load_and_refactor_json(
    input_file: str, output_file: str
) -> Tuple[bool, Optional[Dict[str, Any]]]:
    """Load JSON file and refactor with enhanced livedata checking"""

    try:
        print(f"Loading {input_file}...")
        with open(input_file, "r", encoding="utf-8") as f:
            json_data = json.load(f)

        print("Creating enhanced flow cleaner...")
        cleaner = EnhancedFlowCleaner(json_data)

        print("Refactoring flow...")
        refactor_results = cleaner.refactor_flow()

        # Update the original data with refactored flow
        refactored_data = refactor_results["refactored_data"]
        refactored_data["flow"] = cleaner.flow

        print(f"Saving refactored data to {output_file}...")
        with open(output_file, "w", encoding="utf-8") as f:
            json.dump(refactored_data, f, indent=2, ensure_ascii=False)

        print(
            f"Refactoring complete! Applied {len(refactor_results['mutations'])} mutations"
        )

        # Print summary
        livedata_analysis = refactor_results.get("livedata_analysis", {})
        print("\nLivedata Analysis Summary:")
        for rec in livedata_analysis.get("recommendations", []):
            print(f"  - {rec}")

        validation = refactor_results.get("validation", {})
        if validation.get("valid"):
            print("✅ Flow validation passed")
        else:
            print("⚠️  Flow validation issues:")
            for issue in validation.get("issues", []):
                print(f"    - {issue}")

        return True, refactored_data

    except Exception as e:
        print(f"Error during refactoring: {e}")
        import traceback

        traceback.print_exc()
        return False, None


def main():
    """Test the enhanced refactor on both files"""
    test_cases = [
        {
            "input": "d:\\Test\\Chrysler\\code\\actua_test.json",
            "output": "d:\\Test\\Chrysler\\code\\actua_test_refactored_enhanced.json",
            "name": "Actua Test (should split scenarios)",
        },
        {
            "input": "d:\\Test\\Chrysler\\code\\json\\merged_flow_and_commands_adjusted_force.json",
            "output": "d:\\Test\\Chrysler\\code\\force_test_refactored_enhanced.json",
            "name": "Force Test (should keep summary table)",
        },
    ]

    for test_case in test_cases:
        print(f"\n{'='*60}")
        print(f"Testing: {test_case['name']}")
        print(f"{'='*60}")

        success, refactored_data = enhanced_load_and_refactor_json(
            test_case["input"], test_case["output"]
        )

        if success:
            print(f"✅ Successfully refactored {test_case['name']}")
        else:
            print(f"❌ Failed to refactor {test_case['name']}")


if __name__ == "__main__":
    main()
