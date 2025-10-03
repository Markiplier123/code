"""
ScenarioManager: Manages scenario detection, livedata creation, and continuation cloning
"""

import copy
from typing import Dict, List, Any, Set, Tuple, Optional
from .flow_utils import generate_unique_id, extract_step_targets, update_step_targets


class ScenarioManager:
    """Manages scenario detection and livedata step creation"""

    def __init__(self, flow: List[Dict[str, Any]], flow_graph):
        self.flow = flow
        self.flow_graph = flow_graph

    def detect_scenarios(self) -> List[Tuple[Dict[str, Any], Dict[str, Any]]]:
        """Detect READ->livedata scenarios that need processing"""
        scenarios = []
        read_steps = self.flow_graph.find_read_steps()

        for read_step in read_steps:
            # Find the first livedata step after this read step
            livedata_step = self._find_first_livedata_after_read(read_step)

            if livedata_step:
                scenarios.append((read_step, livedata_step))

        return scenarios

    def _find_first_livedata_after_read(
        self, read_step: Dict[str, Any]
    ) -> Optional[Dict[str, Any]]:
        """Find the first livedata step that follows a READ step"""
        visited = set()
        queue = [read_step["id"]]

        while queue:
            current_id = queue.pop(0)
            if current_id in visited:
                continue
            visited.add(current_id)

            current_step = self.flow_graph.get_step(current_id)
            if not current_step:
                continue

            # Skip the starting read step itself
            if current_step["id"] != read_step["id"]:
                if current_step.get("action") == "livedata":
                    return current_step

            # Add all outbound targets to queue
            targets = self.flow_graph.get_outbound_targets(current_id)
            queue.extend(targets)

        return None

    def create_livedata_step_for_read(
        self, read_step: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Create a livedata step based on READ step's result items with better naming"""
        step_ids = self.flow_graph.get_all_step_ids()

        # Generate better ID using flow_analyzer style
        livedata_id = generate_unique_id(f"{read_step['id']}_livedata", step_ids)

        # Create livedata items from read step items
        livedata_items = []
        for item in read_step.get("items", []):
            livedata_item = {
                "name": item.get("name", ""),
                "datatype": item.get("datatype", "string"),
                "source_item": item.get("name", ""),  # Track source
            }
            livedata_items.append(livedata_item)

        # Generate better title using read step info
        read_title = read_step.get("title", "").replace(" ", "_")
        scenario_name = f"Scenario_{read_step['id']}_{read_title}"

        livedata_step = {
            "id": livedata_id,
            "title": f"Actuator Results Table ({scenario_name})",
            "action": "livedata",
            "message": "$ResultMessage",
            "livedata_show": [
                {
                    "from": read_step["id"],
                    "items": read_step.get("items", []),
                }
            ],
        }

        return livedata_step

    def clone_continuation_for_scenario(
        self, scenario_livedata_step: Dict[str, Any], new_livedata_step: Dict[str, Any]
    ) -> List[Dict[str, Any]]:
        """Clone the continuation after a scenario livedata step for the new livedata"""
        # Discover the continuation sequence after the scenario livedata
        continuation = self.flow_graph.discover_continuation(
            scenario_livedata_step["id"]
        )

        if not continuation:
            return []

        # Clone the continuation with new IDs
        cloned_steps, target_mapping = self._clone_steps_with_new_ids(continuation)

        # Update targets within cloned steps
        for step in cloned_steps:
            update_step_targets(step, target_mapping)

        # Connect new livedata to the cloned continuation
        if cloned_steps:
            first_cloned_id = cloned_steps[0]["id"]
            new_livedata_step["target"] = first_cloned_id

        return cloned_steps

    def _clone_steps_with_new_ids(
        self, steps: List[Dict[str, Any]]
    ) -> Tuple[List[Dict[str, Any]], Dict[str, str]]:
        """Clone steps with new unique IDs using better naming pattern"""
        cloned_steps = []
        target_mapping = {}
        step_ids = self.flow_graph.get_all_step_ids()

        # Add any steps that were already created during this cleaning process
        for step in self.flow:
            step_ids.add(step["id"])

        # First pass: create clones with new IDs using flow_analyzer style
        for step in steps:
            cloned_step = copy.deepcopy(step)
            old_id = step["id"]

            # Generate better scenario-based ID like flow_analyzer
            read_title = step.get("title", "").lower().replace(" ", "_")
            new_id = generate_unique_id(f"{old_id}_scenario_{read_title}", step_ids)
            step_ids.add(new_id)

            cloned_step["id"] = new_id
            target_mapping[old_id] = new_id
            cloned_steps.append(cloned_step)

        return cloned_steps, target_mapping

    def link_read_to_livedata(
        self, read_step: Dict[str, Any], livedata_step: Dict[str, Any]
    ):
        """Link a READ step to its corresponding livedata step"""
        # Set the READ step to target the livedata step
        read_step["target"] = livedata_step["id"]

        # Remove any other targets that might exist
        if "if_true_goto" in read_step:
            del read_step["if_true_goto"]
        if "if_false_goto" in read_step:
            del read_step["if_false_goto"]

    def process_scenario(
        self, read_step: Dict[str, Any], scenario_livedata_step: Dict[str, Any]
    ) -> List[Dict[str, Any]]:
        """Process a complete READ->livedata scenario"""
        # Create new livedata step for the READ
        new_livedata_step = self.create_livedata_step_for_read(read_step)

        # Clone the continuation after scenario livedata
        cloned_continuation = self.clone_continuation_for_scenario(
            scenario_livedata_step, new_livedata_step
        )

        # Link READ to new livedata
        self.link_read_to_livedata(read_step, new_livedata_step)

        # Return all new steps to be added
        new_steps = [new_livedata_step] + cloned_continuation
        return new_steps

    def validate_scenario_requirements(
        self, read_step: Dict[str, Any], livedata_step: Dict[str, Any]
    ) -> bool:
        """Validate that a scenario meets processing requirements"""
        # READ step must have result items
        if not read_step.get("items") or len(read_step.get("items", [])) == 0:
            return False

        # Livedata step must exist and be reachable
        if not livedata_step or livedata_step.get("action") != "livedata":
            return False

        return True

    def get_scenario_stats(self) -> Dict[str, int]:
        """Get statistics about scenarios in the flow"""
        scenarios = self.detect_scenarios()
        read_steps = self.flow_graph.find_read_steps()
        livedata_steps = self.flow_graph.find_livedata_steps()

        return {
            "total_scenarios": len(scenarios),
            "total_read_steps": len(read_steps),
            "total_livedata_steps": len(livedata_steps),
            "processed_read_steps": len(
                [
                    s
                    for s in scenarios
                    if self.validate_scenario_requirements(s[0], s[1])
                ]
            ),
        }
