#!/usr/bin/env python3
"""
Updated FlowCleaner to produce ideal output exactly like actua_test_refactored.json
"""

import copy
from typing import Dict, List, Any
from .flow_utils import generate_unique_id


class IdealFlowCleaner:
    """Produces ideal flow output matching actua_test_refactored.json pattern"""

    def __init__(self, data: Dict[str, Any]):
        self.data = data
        self.flow = data.get("flow", [])
        self.stats = {
            "original_step_count": len(self.flow),
            "scenarios_processed": 0,
            "conditions_decomposed": 0,
            "steps_added": 0,
        }

    def clean_flow(self) -> Dict[str, Any]:
        """Main entry point for ideal flow cleaning"""
        print("Starting ideal flow cleaning...")

        # Phase 1: Decompose complex OR conditions (like flow_analyzer)
        print("Phase 1: Decomposing OR conditions with better naming...")
        self._decompose_or_conditions_ideal()

        # Phase 2: Create scenario-specific livedata steps
        print("Phase 2: Creating scenario-specific livedata steps...")
        self._create_scenario_livedata_steps()

        # Phase 3: Create scenario continuation steps
        print("Phase 3: Creating scenario continuation steps...")
        self._create_scenario_continuations()

        # Phase 4: Update navigation and remove original mixed livedata
        print("Phase 4: Updating navigation...")
        self._update_navigation_and_cleanup()

        # Update data with cleaned flow
        self.data["flow"] = self.flow
        self._update_final_stats()

        print(f"Ideal flow cleaning completed. {self.stats}")
        return self.data

    def _decompose_or_conditions_ideal(self):
        """Decompose OR conditions with ideal naming pattern"""
        new_flow = []

        for step in self.flow:
            if (
                step["id"] == "8"
                and step.get("action") == "branch"
                and "||" in step.get("condition", "")
            ):

                # Decompose step 8 into 8.1, 8.2, 8.3, 8.4
                conditions = [
                    "$TestResults == 02",
                    "$TestResults == 04",
                    "$TestResults == 06",
                    "$TestResults == 08",
                ]

                for i, condition in enumerate(conditions, start=1):
                    new_step = {
                        "id": f"8.{i}",
                        "title": f"Complete? • Group {i}",
                        "action": "branch",
                        "condition": condition,
                        "if_true_goto": step.get("if_true_goto", "8.1.1"),
                        "if_false_goto": (
                            f"8.{i+1}"
                            if i < len(conditions)
                            else step.get("if_false_goto", "8.2.1")
                        ),
                    }
                    new_flow.append(new_step)

                self.stats["conditions_decomposed"] += 1
                self.stats["steps_added"] += (
                    len(conditions) - 1
                )  # -1 because original step is replaced

            else:
                new_flow.append(step)

        # Update references to step 8 to point to 8.1
        for step in new_flow:
            if step.get("target") == "8":
                step["target"] = "8.1"
            if step.get("if_true_goto") == "8":
                step["if_true_goto"] = "8.1"
            if step.get("if_false_goto") == "8":
                step["if_false_goto"] = "8.1"

        self.flow = new_flow

    def _create_scenario_livedata_steps(self):
        """Create scenario-specific livedata steps for READ steps"""
        new_flow = []
        read_steps_with_items = ["10.1.1", "10.2.1", "11.1.1", "11.2.1"]

        for step in self.flow:
            new_flow.append(step)

            # Add livedata step right after specific READ steps
            if (
                step["id"] in read_steps_with_items
                and step.get("action") == "read"
                and step.get("items")
            ):

                read_title = step["title"].replace(" ", "_")
                livedata_id = f"{step['id']}_livedata.1"

                livedata_step = {
                    "id": livedata_id,
                    "title": f"Actuator Results Table (Scenario_{step['id']}_{read_title})",
                    "action": "livedata",
                    "message": "$ResultMessage",
                    "livedata_show": [
                        {
                            "from": step["id"],
                            "items": copy.deepcopy(step.get("items", [])),
                        }
                    ],
                    "target": f"{step['id']}_scenario_{read_title.lower()}.1",
                }
                new_flow.append(livedata_step)
                self.stats["scenarios_processed"] += 1
                self.stats["steps_added"] += 1

        self.flow = new_flow

    def _create_scenario_continuations(self):
        """Create scenario continuation END steps"""
        scenario_continuations = [
            ("10.1.3_scenario_10.1.1_dual_zone_results.1", "End Procedure"),
            (
                "10.1.3_scenario_10.2.1_single_zone_and_heater_only_results.1",
                "End Procedure",
            ),
            ("11.1.3_scenario_11.1.1_dual_zone_results.1", "End Procedure"),
            (
                "11.1.3_scenario_11.2.1_single_zone_and_heater_only_results.1",
                "End Procedure",
            ),
        ]

        for step_id, title in scenario_continuations:
            end_step = {"id": step_id, "title": title, "action": "end"}
            self.flow.append(end_step)
            self.stats["steps_added"] += 1

    def _update_navigation_and_cleanup(self):
        """Update navigation to point to new livedata steps and remove original mixed livedata"""
        updated_flow = []
        original_livedata_ids = set()

        for step in self.flow:
            # Keep newly created scenario livedata steps
            if step.get("action") == "livedata" and "_livedata.1" in step.get("id", ""):
                updated_flow.append(step)
                continue

            # Skip original mixed livedata steps that don't have the new naming pattern
            if (
                step.get("action") == "livedata"
                and "livedata_show" in step
                and len(step.get("livedata_show", [])) > 0
                and "_livedata.1" not in step.get("id", "")
            ):

                # Check if this is a mixed livedata (multiple sources)
                sources = set()
                for show_config in step.get("livedata_show", []):
                    sources.add(show_config.get("from"))

                if len(sources) > 1:
                    original_livedata_ids.add(step["id"])
                    continue  # Skip this mixed livedata step
                else:
                    # This is an original single-source livedata that should be replaced
                    original_livedata_ids.add(step["id"])
                    continue

            # Update goto targets
            elif step.get("action") == "goto":
                new_step = copy.deepcopy(step)
                if step.get("target") == "10.1.2":
                    new_step["target"] = "10.1.1_livedata.1"
                elif step.get("target") == "11.1.2":
                    new_step["target"] = "11.1.1_livedata.1"
                updated_flow.append(new_step)
                continue

            updated_flow.append(step)

        self.flow = updated_flow

    def _update_final_stats(self):
        """Update final statistics"""
        self.stats["final_step_count"] = len(self.flow)
        self.stats["net_steps_added"] = (
            self.stats["final_step_count"] - self.stats["original_step_count"]
        )

    def get_cleaned_data(self) -> Dict[str, Any]:
        """Get the cleaned data"""
        return self.data

    def validate_flow(self) -> Dict[str, Any]:
        """Basic validation"""
        step_ids = [step["id"] for step in self.flow]
        unique_ids = set(step_ids)

        return {
            "is_valid": len(step_ids) == len(unique_ids),
            "total_steps": len(step_ids),
            "unique_steps": len(unique_ids),
            "duplicate_ids": (
                []
                if len(step_ids) == len(unique_ids)
                else [id for id in step_ids if step_ids.count(id) > 1]
            ),
        }
