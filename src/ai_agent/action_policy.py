from dataclasses import dataclass

from src.ai_agent.config import AgentSettings
from src.ai_agent.schemas import Action, Drag, Tap


class PolicyViolation(RuntimeError):
    pass


@dataclass(frozen=True)
class Bounds:
    x: int
    y: int
    width: int
    height: int

    def contains(self, x: int, y: int) -> bool:
        return self.x <= x < self.x + self.width and self.y <= y < self.y + self.height


@dataclass(frozen=True)
class Geometry:
    size: tuple[int, int]
    window: Bounds
    viewport: Bounds
    orientation: str

    def validate(self) -> None:
        width, height = self.size
        if (
            self.orientation != "PORTRAIT"
            or width >= height
            or self.window != Bounds(0, 0, width, height)
            or self.viewport.width < 1
            or self.viewport.height < 1
            or not self.window.contains(self.viewport.x, self.viewport.y)
            or not self.window.contains(
                self.viewport.x + self.viewport.width - 1,
                self.viewport.y + self.viewport.height - 1,
            )
        ):
            raise PolicyViolation("Unsupported screenshot and touch viewport geometry")

    def pixel(self, point: list[float], scale: int) -> tuple[int, int]:
        self.validate()
        if not all(0 <= value <= scale for value in point):
            raise PolicyViolation("Coordinate is outside the normalized screen")
        nx, ny = point
        width, height = self.size
        x, y = round(nx * (width - 1) / scale), round(ny * (height - 1) / scale)
        if not self.viewport.contains(x, y):
            raise PolicyViolation("Coordinate falls outside the application viewport")
        return x, y


class ActionPolicy:
    def __init__(self, settings: AgentSettings, target_package: str):
        self.settings = settings
        self.target_package = target_package

    def check_package(self, package: str) -> None:
        if package != self.target_package and not self.settings.allow_external_packages:
            raise PolicyViolation(
                "Foreground package differs from the configured application"
            )

    def points(self, action: Action, geometry: Geometry) -> list[tuple[int, int]]:
        if action.action_type == "navigate_home" and not self.settings.allow_home:
            raise PolicyViolation("Home navigation is disabled")
        geometry.validate()
        points = []
        if isinstance(action, Tap):
            points = [action.coordinate]
        elif isinstance(action, Drag):
            points = [action.start_coordinate, action.end_coordinate]
        return [
            geometry.pixel(point, self.settings.coordinate_scale) for point in points
        ]
