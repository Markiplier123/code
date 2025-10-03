import json
from typing import List, Dict, Set, Tuple


class PathAnalyzer:
    """
    Phân tích UI paths từ JSON flow
    """
    
    def __init__(self):
        self.ui_actions = ["display", "display_progress_bar", "livedata", "choice", "end"]
        self.delay_threshold = 3000  # ms

    def load_json_flow(self, file_path: str) -> Dict:
        """Load the JSON flow file"""
        with open(file_path, "r", encoding="utf-8") as f:
            return json.load(f)

    def is_ui_action(self, action: str, delay_ms: int = None) -> bool:
        """Check if an action is a UI action that ends/starts a path"""
        if action in self.ui_actions:
            return True

        # Check for delay_ms > 3000
        if action == "delay_ms" and delay_ms and delay_ms >= self.delay_threshold:
            return True

        return False

    def find_next_step(self, flow_items: List[Dict], current_id: str) -> str:
        """Find the next step in sequential flow"""
        current_index = None
        for i, item in enumerate(flow_items):
            if item["id"] == current_id:
                current_index = i
                break

        if current_index is not None and current_index + 1 < len(flow_items):
            return flow_items[current_index + 1]["id"]

        return None

    def get_possible_next_steps(self, flow_items: List[Dict], current_id: str) -> List[str]:
        """Get all possible next steps from current step"""
        current_step = None
        for item in flow_items:
            if item["id"] == current_id:
                current_step = item
                break

        if not current_step:
            return []

        next_steps = []
        action = current_step.get("action", "")

        if action == "branch":
            # Branch action has conditional paths
            if_true = current_step.get("if_true_goto")
            if_false = current_step.get("if_false_goto")
            if if_true:
                next_steps.append(if_true)
            if if_false:
                next_steps.append(if_false)
        elif action == "goto":
            # Goto action jumps to target
            target = current_step.get("target")
            if target:
                next_steps.append(target)
        elif action == "end":
            # End action terminates flow
            return []
        else:
            # Sequential flow - go to next step
            next_step = self.find_next_step(flow_items, current_id)
            if next_step:
                next_steps.append(next_step)

        return next_steps
    def trace_paths(
        self,
        flow_items: List[Dict],
        start_id: str,
        visited: Set[str] = None,
        current_path: List[str] = None,
    ) -> List[List[str]]:
        """Trace all possible paths from a starting point until UI action is reached"""
        if visited is None:
            visited = set()
        if current_path is None:
            current_path = []

        # Avoid infinite loops
        if start_id in visited:
            return []

        visited.add(start_id)
        current_path.append(start_id)

        # Find current step
        current_step = None
        for item in flow_items:
            if item["id"] == start_id:
                current_step = item
                break

        if not current_step:
            return [current_path.copy()]

        action = current_step.get("action", "")
        delay_ms = current_step.get("delay_ms")

        # Check if this is a UI action (path endpoint)
        if self.is_ui_action(action, delay_ms):
            return [current_path.copy()]

        # Get next possible steps
        next_steps = self.get_possible_next_steps(flow_items, start_id)

        if not next_steps:
            return [current_path.copy()]

        all_paths = []
        for next_step in next_steps:
            # Create new visited set and path for each branch
            new_visited = visited.copy()
            new_path = current_path.copy()
            paths = self.trace_paths(flow_items, next_step, new_visited, new_path)
            all_paths.extend(paths)

        return all_paths


    def find_ui_starting_points(self, flow_items: List[Dict]) -> List[str]:
        """Find all steps that are UI actions (potential path starting points)"""
        ui_steps = []

        for item in flow_items:
            action = item.get("action", "")
            delay_ms = item.get("delay_ms")

            if self.is_ui_action(action, delay_ms):
                ui_steps.append(item["id"])

        return ui_steps

    def analyze_flow_paths(self, file_path: str) -> List[Tuple[int, List[str]]]:
        """Analyze the JSON flow and return all UI paths"""
        data = self.load_json_flow(file_path)
        flow_items = data.get("flow", [])

        # Find all UI starting points
        ui_steps = self.find_ui_starting_points(flow_items)

        all_paths = []
        path_counter = 1

        for ui_step in ui_steps:
            # For each UI step, trace paths until next UI step
            next_steps = self.get_possible_next_steps(flow_items, ui_step)

            if not next_steps:
                step = next((item for item in flow_items if item["id"] == ui_step), None)
                # This is an endpoint (like 'end' action)
                all_paths.append((path_counter, [ui_step]))
                path_counter += 1
            else:
                # Trace paths from this UI step
                for next_step in next_steps:
                    paths = self.trace_paths(flow_items, next_step)
                    for path in paths:
                        
                        # Add the starting UI step to the beginning of the path
                        full_path = [ui_step] + path
                        if not (len(full_path) == 1 and flow_items and 
                                next((item for item in flow_items if item["id"] == full_path[0]), {}).get("action") == "end"):
                            all_paths.append((path_counter, full_path))
                            path_counter += 1

        return all_paths
