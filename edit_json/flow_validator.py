"""
FlowValidator: Handles flow integrity validation and consistency checks
"""

from typing import Dict, List, Any, Set, Tuple, Optional


class FlowValidator:
    """Validates flow integrity and consistency"""

    def __init__(self, flow: List[Dict[str, Any]], flow_graph):
        self.flow = flow
        self.flow_graph = flow_graph

    def validate_flow(self) -> Dict[str, Any]:
        """Comprehensive flow validation"""
        validation_results = {
            "is_valid": True,
            "errors": [],
            "warnings": [],
            "dead_links": [],
            "orphaned_steps": [],
            "duplicate_ids": [],
            "step_count": len(self.flow),
            "unique_ids": len(set(s["id"] for s in self.flow)),
        }

        # Check for duplicate IDs with details
        duplicate_ids = self.find_duplicate_ids()
        validation_results["duplicate_ids"] = duplicate_ids
        if duplicate_ids:
            validation_results["errors"].append(
                f"Found {len(duplicate_ids)} duplicate step IDs: {', '.join(duplicate_ids)}"
            )
            validation_results["is_valid"] = False

        # Check for dead links
        dead_links = self.find_dead_links()
        validation_results["dead_links"] = dead_links
        if dead_links:
            validation_results["errors"].append(f"Found {len(dead_links)} dead links")
            validation_results["is_valid"] = False

        # Check for orphaned steps
        orphaned_steps = self.find_orphaned_steps()
        validation_results["orphaned_steps"] = orphaned_steps
        if orphaned_steps:
            validation_results["warnings"].append(
                f"Found {len(orphaned_steps)} orphaned steps"
            )

        # Check for missing required fields
        missing_fields = self.check_required_fields()
        if missing_fields:
            validation_results["errors"].extend(missing_fields)
            validation_results["is_valid"] = False

        # Check for circular references
        circular_refs = self.find_circular_references()
        if circular_refs:
            validation_results["warnings"].append(
                f"Found potential circular references: {circular_refs}"
            )

        return validation_results

    def find_duplicate_ids(self) -> List[str]:
        """Find all duplicate step IDs"""
        id_counts = {}
        for step in self.flow:
            step_id = step.get("id", "MISSING_ID")
            id_counts[step_id] = id_counts.get(step_id, 0) + 1

        return [step_id for step_id, count in id_counts.items() if count > 1]

    def find_dead_links(self) -> List[Dict[str, str]]:
        """Find all dead links (targets that don't exist)"""
        dead_links = []
        all_step_ids = self.flow_graph.get_all_step_ids()

        for step in self.flow:
            step_id = step["id"]

            # Check direct target
            if "target" in step:
                target = step["target"]
                if target not in all_step_ids:
                    dead_links.append({"from": step_id, "to": target, "type": "target"})

            # Check branch targets
            if step.get("action") == "branch":
                if "if_true_goto" in step:
                    target = step["if_true_goto"]
                    if target and target not in all_step_ids:
                        dead_links.append(
                            {"from": step_id, "to": target, "type": "if_true_goto"}
                        )

                if "if_false_goto" in step:
                    target = step["if_false_goto"]
                    if target and target not in all_step_ids:
                        dead_links.append(
                            {"from": step_id, "to": target, "type": "if_false_goto"}
                        )

                # Check branches array
                if "branches" in step:
                    for i, branch in enumerate(step["branches"]):
                        if "target" in branch:
                            target = branch["target"]
                            if target not in all_step_ids:
                                dead_links.append(
                                    {
                                        "from": step_id,
                                        "to": target,
                                        "type": f"branch[{i}].target",
                                    }
                                )

            # Check button targets
            if "buttons" in step:
                for i, button in enumerate(step["buttons"]):
                    if "target" in button:
                        target = button["target"]
                        if target not in all_step_ids:
                            dead_links.append(
                                {
                                    "from": step_id,
                                    "to": target,
                                    "type": f"button[{i}].target",
                                }
                            )

        return dead_links

    def find_orphaned_steps(self) -> List[str]:
        """Find steps that are not reachable from the start"""
        if not self.flow:
            return []

        # Start from first step
        reachable = set()
        queue = [self.flow[0]["id"]]

        while queue:
            current_id = queue.pop(0)
            if current_id in reachable or not self.flow_graph.step_exists(current_id):
                continue

            reachable.add(current_id)

            # Add all outbound targets
            targets = self.flow_graph.get_outbound_targets(current_id)
            queue.extend(targets)

        # Find unreachable steps
        all_step_ids = self.flow_graph.get_all_step_ids()
        orphaned = all_step_ids - reachable

        return list(orphaned)

    def check_required_fields(self) -> List[str]:
        """Check for missing required fields"""
        errors = []

        for step in self.flow:
            step_id = step.get("id", "MISSING_ID")

            # Every step must have an ID
            if "id" not in step:
                errors.append(f"Step missing required field 'id'")
                continue

            # Every step must have an action
            if "action" not in step:
                errors.append(f"Step '{step_id}' missing required field 'action'")

            # Branch steps must have condition
            if step.get("action") == "branch":
                if "condition" not in step:
                    errors.append(
                        f"Branch step '{step_id}' missing required field 'condition'"
                    )

                # Should have at least one target
                has_target = any(
                    [
                        "if_true_goto" in step,
                        "if_false_goto" in step,
                        "target" in step,
                        step.get("branches"),
                    ]
                )
                if not has_target:
                    errors.append(f"Branch step '{step_id}' has no targets")

            # Read steps should have items if they produce results
            if step.get("action") == "read" and "target" in step:
                if not step.get("items"):
                    errors.append(f"Read step '{step_id}' has target but no items")

        return errors

    def find_circular_references(self) -> List[List[str]]:
        """Find potential circular references in the flow"""
        cycles = []
        visited = set()
        rec_stack = set()

        def has_cycle(step_id: str, path: List[str]) -> bool:
            if step_id in rec_stack:
                # Found a cycle
                cycle_start = path.index(step_id)
                cycle = path[cycle_start:] + [step_id]
                cycles.append(cycle)
                return True

            if step_id in visited:
                return False

            visited.add(step_id)
            rec_stack.add(step_id)
            path.append(step_id)

            # Check all outbound targets
            for target in self.flow_graph.get_outbound_targets(step_id):
                if self.flow_graph.step_exists(target):
                    has_cycle(target, path[:])

            rec_stack.remove(step_id)
            path.pop()
            return False

        # Check from each step
        for step in self.flow:
            if step["id"] not in visited:
                has_cycle(step["id"], [])

        return cycles

    def validate_step_consistency(self, step: Dict[str, Any]) -> Dict[str, Any]:
        """Validate consistency of a single step"""
        step_id = step.get("id", "UNKNOWN")
        issues = []

        # Check action-specific requirements
        action = step.get("action")

        if action == "branch":
            # Branch steps should have meaningful conditions
            condition = step.get("condition", "").strip()
            if not condition:
                issues.append("Empty condition")

            # Check for unreachable branches
            true_target = step.get("if_true_goto")
            false_target = step.get("if_false_goto")

            if true_target == false_target and true_target is not None:
                issues.append("Both branch targets are identical")

        elif action == "read":
            # Read steps should have items or be terminal
            has_items = step.get("items") and len(step.get("items", [])) > 0
            has_target = "target" in step

            if has_target and not has_items:
                issues.append("Read step with target should have items")

        elif action == "livedata":
            # Livedata steps should have items
            has_items = step.get("items") and len(step.get("items", [])) > 0
            if not has_items:
                issues.append("Livedata step should have items")

        return {
            "step_id": step_id,
            "action": action,
            "issues": issues,
            "is_valid": len(issues) == 0,
        }

    def get_flow_statistics(self) -> Dict[str, Any]:
        """Get comprehensive flow statistics"""
        action_counts = {}
        for step in self.flow:
            action = step.get("action", "unknown")
            action_counts[action] = action_counts.get(action, 0) + 1

        # Count edges
        total_edges = sum(
            len(targets) for targets in self.flow_graph.outbound_edges.values()
        )

        # Count steps with multiple inbound connections
        hub_steps = [
            step_id
            for step_id, sources in self.flow_graph.inbound_edges.items()
            if len(sources) > 1
        ]

        return {
            "total_steps": len(self.flow),
            "action_counts": action_counts,
            "total_edges": total_edges,
            "hub_steps": len(hub_steps),
            "hub_step_ids": hub_steps[:10],  # First 10 for brevity
            "avg_edges_per_step": total_edges / len(self.flow) if self.flow else 0,
        }
