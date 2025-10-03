"""
FlowCleaner: Main orchestrator class that coordinates all flow cleaning operations
"""

from typing import Dict, List, Any, Tuple, Optional
from .flow_graph import FlowGraph
from .condition_decomposer import ConditionDecomposer
from .scenario_manager import ScenarioManager
from .flow_validator import FlowValidator
from .flow_utils import generate_unique_id


class FlowCleaner:
    """Main orchestrator for flow cleaning and refactoring operations"""

    def __init__(self, data: Dict[str, Any]):
        self.data = data
        self.flow = data.get("flow", [])

        # Initialize specialized components
        self.flow_graph = FlowGraph(self.flow)
        self.condition_decomposer = ConditionDecomposer(self.flow)
        self.scenario_manager = ScenarioManager(self.flow, self.flow_graph)
        self.validator = FlowValidator(self.flow, self.flow_graph)

        # Statistics tracking
        self.stats = {
            "original_step_count": len(self.flow),
            "scenarios_processed": 0,
            "conditions_decomposed": 0,
            "steps_added": 0,
        }

    def clean_flow(self) -> Dict[str, Any]:
        """Main entry point for flow cleaning - implements v2 and v3 requirements"""
        print("Starting flow cleaning...")

        # Phase 1: Process v2 requirements (scenario-per-screen)
        print("Phase 1: Processing READ->livedata scenarios...")
        self._process_read_livedata_scenarios()

        # Phase 2: Process v3 requirements (complex condition decomposition)
        print("Phase 2: Decomposing complex OR conditions...")
        self._decompose_complex_conditions()

        # Phase 3: Validate the cleaned flow
        print("Phase 3: Validating cleaned flow...")
        validation_result = self.validator.validate_flow()

        # Update data with cleaned flow
        self.data["flow"] = self.flow

        # Generate summary
        self._update_final_stats()

        print(f"Flow cleaning completed. {self.stats}")
        if not validation_result["is_valid"]:
            print(f"Validation warnings: {validation_result}")

        return self.data

    def _process_read_livedata_scenarios(self):
        """Process v2 requirement: scenario-per-screen with READ->livedata (flow_analyzer style)"""
        scenarios = self.scenario_manager.detect_scenarios()

        for read_step, livedata_step in scenarios:
            if not self.scenario_manager.validate_scenario_requirements(
                read_step, livedata_step
            ):
                continue

            print(f"Processing scenario: {read_step['id']} -> {livedata_step['id']}")

            # Create scenario-specific livedata using flow_analyzer style
            scenario_livedata = self.scenario_manager.create_livedata_step_for_read(
                read_step
            )

            # Find where to insert the new livedata (right after the read step)
            read_index = next(
                i for i, step in enumerate(self.flow) if step["id"] == read_step["id"]
            )

            # Create simple continuation (just the END step)
            continuation_steps = self._create_simple_continuation(
                read_step, scenario_livedata["id"]
            )

            # Set the livedata to target the continuation
            if continuation_steps:
                scenario_livedata["target"] = continuation_steps[0]["id"]

            # Insert the new livedata step and continuation
            self.flow.insert(read_index + 1, scenario_livedata)
            self.flow.extend(continuation_steps)

            self.stats["steps_added"] += 1 + len(continuation_steps)
            self.stats["scenarios_processed"] += 1

        # Update navigation to point to new livedata steps
        self._update_navigation_to_scenario_livedata()

        # Rebuild graph after adding new steps
        if scenarios:
            self.flow_graph.rebuild_graph()

    def _create_simple_continuation(
        self, read_step: Dict[str, Any], livedata_id: str
    ) -> List[Dict[str, Any]]:
        """Create simple continuation like flow_analyzer (just END steps with good names)"""
        read_title = read_step.get("title", "").lower().replace(" ", "_")
        step_ids = set(s["id"] for s in self.flow)

        end_step_id = generate_unique_id(
            f"{read_step['id']}_scenario_{read_title}", step_ids
        )

        end_step = {"id": end_step_id, "title": "End Procedure", "action": "end"}

        return [end_step]

    def _update_navigation_to_scenario_livedata(self):
        """Update navigation to point to scenario-specific livedata instead of mixed ones"""
        # Find all original livedata steps that should be replaced
        original_livedata_steps = [
            step
            for step in self.flow
            if step.get("action") == "livedata" and "livedata_show" in step
        ]

        for original_livedata in original_livedata_steps:
            # Check if this is a mixed livedata (shows data from multiple sources)
            sources = set()
            if "livedata_show" in original_livedata:
                for show_config in original_livedata["livedata_show"]:
                    sources.add(show_config.get("from"))

            # If mixed sources, find the new scenario-specific livedata to replace it
            if len(sources) > 1:
                # For now, replace with the first scenario livedata
                scenario_livedata_steps = [
                    step
                    for step in self.flow
                    if step.get("id", "").endswith("_livedata.1")
                ]
                if scenario_livedata_steps:
                    replacement_id = scenario_livedata_steps[0]["id"]

                    # Update all references to the original livedata
                    for step in self.flow:
                        if step.get("target") == original_livedata["id"]:
                            step["target"] = replacement_id
                        if step.get("if_true_goto") == original_livedata["id"]:
                            step["if_true_goto"] = replacement_id
                        if step.get("if_false_goto") == original_livedata["id"]:
                            step["if_false_goto"] = replacement_id

                # Remove the original mixed livedata
                self.flow = [
                    step for step in self.flow if step["id"] != original_livedata["id"]
                ]

    def _decompose_complex_conditions(self):
        """Process v3 requirement: decompose complex OR conditions"""
        steps_to_add = []

        for step in self.flow[:]:  # Iterate over copy to allow modifications
            if not self.condition_decomposer.is_condition_step(step):
                continue

            condition_info = self.condition_decomposer.extract_condition_logic(step)
            if not condition_info:
                continue

            condition, true_target, false_target = condition_info

            if not self.condition_decomposer.has_complex_or_condition(condition):
                continue

            print(f"Decomposing complex condition in step: {step['id']}")

            # Decompose the condition
            conditions = self.condition_decomposer.decompose_or_conditions(condition)
            if len(conditions) <= 1:
                continue

            # Create condition chain
            new_steps = self.condition_decomposer.create_complex_condition_chain(
                step, conditions, true_target, false_target
            )

            steps_to_add.extend(new_steps)
            self.stats["conditions_decomposed"] += 1

        # Add new condition steps
        if steps_to_add:
            self.flow.extend(steps_to_add)
            self.stats["steps_added"] += len(steps_to_add)
            self.flow_graph.rebuild_graph()

    def validate_flow(self) -> Dict[str, Any]:
        """Validate the current flow"""
        return self.validator.validate_flow()

    def get_flow_statistics(self) -> Dict[str, Any]:
        """Get comprehensive flow statistics"""
        base_stats = self.validator.get_flow_statistics()
        scenario_stats = self.scenario_manager.get_scenario_stats()

        return {**base_stats, **scenario_stats, "processing_stats": self.stats}

    def _update_final_stats(self):
        """Update final statistics"""
        self.stats["final_step_count"] = len(self.flow)
        self.stats["net_steps_added"] = (
            self.stats["final_step_count"] - self.stats["original_step_count"]
        )

    def get_cleaned_data(self) -> Dict[str, Any]:
        """Get the cleaned data"""
        return self.data

    def preview_changes(self) -> Dict[str, Any]:
        """Preview what changes would be made without applying them"""
        # Create a copy for preview
        preview_cleaner = FlowCleaner(self.data.copy())

        # Detect scenarios
        scenarios = preview_cleaner.scenario_manager.detect_scenarios()
        valid_scenarios = [
            s
            for s in scenarios
            if preview_cleaner.scenario_manager.validate_scenario_requirements(
                s[0], s[1]
            )
        ]

        # Count complex conditions
        complex_conditions = []
        for step in preview_cleaner.flow:
            if preview_cleaner.condition_decomposer.is_condition_step(step):
                condition_info = (
                    preview_cleaner.condition_decomposer.extract_condition_logic(step)
                )
                if condition_info:
                    condition = condition_info[0]
                    if preview_cleaner.condition_decomposer.has_complex_or_condition(
                        condition
                    ):
                        conditions = preview_cleaner.condition_decomposer.decompose_or_conditions(
                            condition
                        )
                        if len(conditions) > 1:
                            complex_conditions.append(
                                {
                                    "step_id": step["id"],
                                    "original_condition": condition,
                                    "decomposed_count": len(conditions),
                                }
                            )

        return {
            "current_step_count": len(self.flow),
            "scenarios_to_process": len(valid_scenarios),
            "scenario_details": [
                {"read_step": s[0]["id"], "livedata_step": s[1]["id"]}
                for s in valid_scenarios
            ],
            "conditions_to_decompose": len(complex_conditions),
            "condition_details": complex_conditions,
            "estimated_new_steps": len(valid_scenarios) * 2
            + sum(c["decomposed_count"] - 1 for c in complex_conditions),
        }

    def apply_custom_transformations(
        self, transformations: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """Apply custom transformations to the flow"""
        for transformation in transformations:
            transform_type = transformation.get("type")

            if transform_type == "add_step":
                self._apply_add_step_transformation(transformation)
            elif transform_type == "remove_step":
                self._apply_remove_step_transformation(transformation)
            elif transform_type == "modify_step":
                self._apply_modify_step_transformation(transformation)
            else:
                print(f"Unknown transformation type: {transform_type}")

        # Rebuild graph and validate
        self.flow_graph.rebuild_graph()
        return self.validator.validate_flow()

    def _apply_add_step_transformation(self, transformation: Dict[str, Any]):
        """Apply add step transformation"""
        step_data = transformation.get("step", {})
        position = transformation.get("position", "end")

        if position == "end":
            self.flow.append(step_data)
        elif isinstance(position, int):
            self.flow.insert(position, step_data)
        else:
            print(f"Invalid position for add_step: {position}")

    def _apply_remove_step_transformation(self, transformation: Dict[str, Any]):
        """Apply remove step transformation"""
        step_id = transformation.get("step_id")
        if step_id:
            self.flow = [step for step in self.flow if step.get("id") != step_id]

    def _apply_modify_step_transformation(self, transformation: Dict[str, Any]):
        """Apply modify step transformation"""
        step_id = transformation.get("step_id")
        modifications = transformation.get("modifications", {})

        for step in self.flow:
            if step.get("id") == step_id:
                step.update(modifications)
                break
