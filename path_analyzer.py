import json
from typing import List, Dict, Set, Tuple


def load_json_flow(file_path: str) -> Dict:
    """Load the JSON flow file"""
    with open(file_path, "r", encoding="utf-8") as f:
        return json.load(f)


def is_ui_action(action: str, delay_ms: int = None) -> bool:
    """Check if an action is a UI action that ends/starts a path"""
    ui_actions = ["display", "display_progress_bar", "livedata", "choice", "end"]

    if action in ui_actions:
        return True

    # Check for delay_ms > 3000
    if action == "delay_ms" and delay_ms and delay_ms > 3000:
        return True

    return False


def find_next_step(flow_items: List[Dict], current_id: str) -> str:
    """Find the next step in sequential flow"""
    current_index = None
    for i, item in enumerate(flow_items):
        if item["id"] == current_id:
            current_index = i
            break

    if current_index is not None and current_index + 1 < len(flow_items):
        return flow_items[current_index + 1]["id"]

    return None


def get_possible_next_steps(flow_items: List[Dict], current_id: str) -> List[str]:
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
        next_step = find_next_step(flow_items, current_id)
        if next_step:
            next_steps.append(next_step)

    return next_steps


def trace_paths(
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
    if is_ui_action(action, delay_ms):
        return [current_path.copy()]

    # Get next possible steps
    next_steps = get_possible_next_steps(flow_items, start_id)

    if not next_steps:
        return [current_path.copy()]

    all_paths = []
    for next_step in next_steps:
        # Create new visited set and path for each branch
        new_visited = visited.copy()
        new_path = current_path.copy()
        paths = trace_paths(flow_items, next_step, new_visited, new_path)
        all_paths.extend(paths)

    return all_paths


def find_ui_starting_points(flow_items: List[Dict]) -> List[str]:
    """Find all steps that are UI actions (potential path starting points)"""
    ui_steps = []

    for item in flow_items:
        action = item.get("action", "")
        delay_ms = item.get("delay_ms")

        # Exclude 'end' actions from being starting points
        if is_ui_action(action, delay_ms) and action != "end":
            ui_steps.append(item["id"])

    return ui_steps


def analyze_flow_paths(file_path: str) -> List[Tuple[int, List[str]]]:
    """Analyze the JSON flow and return all UI paths"""
    data = load_json_flow(file_path)
    flow_items = data.get("flow", [])

    # Find all UI starting points
    ui_steps = find_ui_starting_points(flow_items)

    all_paths = []
    path_counter = 1

    for ui_step in ui_steps:
        # For each UI step, trace paths until next UI step
        next_steps = get_possible_next_steps(flow_items, ui_step)

        if not next_steps:
            # This is an endpoint (like 'end' action)
            all_paths.append((path_counter, [ui_step]))
            path_counter += 1
        else:
            # Trace paths from this UI step
            for next_step in next_steps:
                paths = trace_paths(flow_items, next_step)
                for path in paths:
                    # Add the starting UI step to the beginning of the path
                    full_path = [ui_step] + path
                    all_paths.append((path_counter, full_path))
                    path_counter += 1

    return all_paths


def main():
    """Main function to analyze the flow and print results"""
    file_path = "test.json"

    try:
        paths = analyze_flow_paths(file_path)

        print("Flow UI Paths Analysis")
        print("=" * 50)
        print()

        for path_num, path_ids in paths:
            print(f"Path {path_num}: {path_ids}")

        print()
        print(f"Total paths found: {len(paths)}")

        # Also show which actions are in each path
        print("\nDetailed Path Analysis:")
        print("=" * 50)

        data = load_json_flow(file_path)
        flow_items = data.get("flow", [])

        # Create a lookup dictionary for quick access
        flow_dict = {item["id"]: item for item in flow_items}

        for path_num, path_ids in paths:
            print(f"\nPath {path_num}: {path_ids}")
            for step_id in path_ids:
                if step_id in flow_dict:
                    step = flow_dict[step_id]
                    action = step.get("action", "unknown")
                    title = step.get("title", "No title")
                    delay_ms = step.get("delay_ms", "")
                    delay_info = f" (delay: {delay_ms}ms)" if delay_ms else ""
                    print(f"  - ID {step_id}: {action}{delay_info} - {title}")
                else:
                    print(f"  - ID {step_id}: [NOT FOUND]")

    except FileNotFoundError:
        print(f"Error: File '{file_path}' not found.")
    except json.JSONDecodeError as e:
        print(f"Error: Invalid JSON format - {e}")
    except Exception as e:
        print(f"Error: {e}")


if __name__ == "__main__":
    main()
