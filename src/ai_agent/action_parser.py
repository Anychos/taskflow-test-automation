import json
import re
from dataclasses import dataclass

from src.ai_agent.schemas import Action, Drag, Tap, action_adapter

TAG = re.compile(r"<\s*(/?)\s*(think|summary|tool_call)\s*>")
RESPONSE = re.compile(
    r"\s*(?:(?:<think>)?(?P<think>.*?)</think>\s*)?"
    r"(?:<summary>(?P<summary>.*?)</summary>\s*)?"
    r"<tool_call>(?P<action>.*?)</tool_call>\s*",
    re.DOTALL,
)


class InvalidAction(ValueError):
    pass


@dataclass(frozen=True)
class ParsedAction:
    summary: str
    action: Action


def unique_fields(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise InvalidAction("Duplicate key in tool call")
        result[key] = value
    return result


def parse_action(raw: str, scale: int) -> ParsedAction:
    normalized = TAG.sub(r"<\1\2>", raw)
    if normalized.count("<tool_call>") != 1 or normalized.count("</tool_call>") != 1:
        raise InvalidAction("Expected exactly one tool_call")
    match = RESPONSE.fullmatch(normalized)
    if not match or any(
        TAG.search(match[group] or "") for group in ("think", "summary", "action")
    ):
        raise InvalidAction("Unexpected content around tool call")
    try:
        data = json.loads(match["action"], object_pairs_hook=unique_fields)
        action = action_adapter.validate_python(data)
    except (ValueError, RecursionError) as error:
        raise InvalidAction("Tool call is not a valid Sico action") from error

    points = []
    if isinstance(action, Tap):
        points = [action.coordinate]
    elif isinstance(action, Drag):
        points = [action.start_coordinate, action.end_coordinate]
    if any(value > scale for point in points for value in point):
        raise InvalidAction("Coordinate exceeds the configured scale")
    return ParsedAction((match["summary"] or "").strip(), action)
