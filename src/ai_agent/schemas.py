from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter

Coordinate = Annotated[float, Field(ge=0, allow_inf_nan=False)]
Point = Annotated[list[Coordinate], Field(min_length=2, max_length=2)]


class ActionFields(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Tap(ActionFields):
    action_type: Literal["click", "double_tap", "long_press"]
    coordinate: Point


class Drag(ActionFields):
    action_type: Literal["drag"]
    start_coordinate: Point
    end_coordinate: Point


class InputText(ActionFields):
    action_type: Literal["input_text"]
    text: str = Field(min_length=1, max_length=1024)


class Scroll(ActionFields):
    action_type: Literal["scroll"]
    direction: Literal["up", "down", "left", "right"]


class Key(ActionFields):
    action_type: Literal["navigate_back", "navigate_home", "keyboard_enter", "wait"]


class Status(ActionFields):
    action_type: Literal["status"]
    goal_status: Literal["complete", "infeasible"]


class Answer(ActionFields):
    action_type: Literal["answer"]
    text: str = Field(max_length=1024)


Action = Annotated[
    Tap | Drag | InputText | Scroll | Key | Status | Answer,
    Field(discriminator="action_type"),
]
action_adapter = TypeAdapter(Action)
