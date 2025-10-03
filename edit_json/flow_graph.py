"""
FlowGraph: Manages flow structure, navigation, and graph operations
"""

from typing import Dict, List, Any, Set, Tuple, Optional


class FlowGraph:
    """Manages the flow graph structure and navigation relationships"""

    def __init__(self, flow: List[Dict[str, Any]]):
        self.flow = flow
        self.by_id = {}
        self.inbound_edges = {}
        self.outbound_edges = {}
        self._build_graph()

    def _build_graph(self):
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

    def rebuild_graph(self):
        """Rebuild the graph after flow modifications"""
        self.by_id.clear()
        self.inbound_edges.clear()
        self.outbound_edges.clear()
        self._build_graph()

    def get_step(self, step_id: str) -> Optional[Dict[str, Any]]:
        """Get a step by ID"""
        return self.by_id.get(step_id)

    def get_outbound_targets(self, step_id: str) -> Set[str]:
        """Get all outbound targets from a step"""
        return self.outbound_edges.get(step_id, set())

    def get_inbound_sources(self, step_id: str) -> Set[str]:
        """Get all inbound sources to a step"""
        return self.inbound_edges.get(step_id, set())

    def find_steps_by_action(self, action: str) -> List[Dict[str, Any]]:
        """Find all steps with a specific action"""
        return [step for step in self.flow if step.get("action") == action]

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
        return self.find_steps_by_action("livedata")

    def discover_continuation(self, start_step_id: str) -> List[Dict[str, Any]]:
        """Discover the full continuation sequence after a step"""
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

        # Start traversal from targets of the start step
        for target in self.outbound_edges.get(start_step_id, set()):
            traverse_continuation(target)

        return continuation

    def get_all_step_ids(self) -> Set[str]:
        """Get all step IDs in the flow"""
        return set(self.by_id.keys())

    def step_exists(self, step_id: str) -> bool:
        """Check if a step exists"""
        return step_id in self.by_id

    def add_steps(self, steps: List[Dict[str, Any]], rebuild: bool = True):
        """Add new steps to the flow"""
        self.flow.extend(steps)
        if rebuild:
            self.rebuild_graph()

    def remove_steps_by_id(self, step_ids: Set[str], rebuild: bool = True):
        """Remove steps by their IDs"""
        self.flow = [step for step in self.flow if step["id"] not in step_ids]
        if rebuild:
            self.rebuild_graph()

    def insert_step_after(
        self, target_step_id: str, new_step: Dict[str, Any], rebuild: bool = True
    ):
        """Insert a new step after the specified step"""
        try:
            target_index = next(
                i for i, step in enumerate(self.flow) if step["id"] == target_step_id
            )
            self.flow.insert(target_index + 1, new_step)
            if rebuild:
                self.rebuild_graph()
        except StopIteration:
            # Target step not found, append at end
            self.flow.append(new_step)
            if rebuild:
                self.rebuild_graph()
