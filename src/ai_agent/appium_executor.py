from dataclasses import dataclass
from io import BytesIO
from time import monotonic, sleep
from typing import Any

from PIL import Image

from src.ai_agent.action_policy import ActionPolicy, Bounds, Geometry, PolicyViolation
from src.ai_agent.config import AppiumSettings
from src.ai_agent.schemas import Action, Drag, InputText, Scroll, Tap
from src.ai_agent.sico_client import remaining

TAP_GESTURES = {
    "click": "mobile: clickGesture",
    "double_tap": "mobile: doubleClickGesture",
    "long_press": "mobile: longClickGesture",
}


@dataclass(frozen=True)
class Frame:
    png: bytes
    geometry: Geometry
    package: str
    preview: bytes

    def resembles(self, other: "Frame") -> bool:
        if self.package != other.package or self.geometry != other.geometry:
            return False
        difference = sum(
            abs(a - b) for a, b in zip(self.preview, other.preview, strict=True)
        )
        return difference < len(self.preview)


class AppiumExecutor:
    def __init__(self, driver: Any, settings: AppiumSettings, policy: ActionPolicy):
        self.driver = driver
        self.settings = settings
        self.policy = policy

    def geometry(self, size: tuple[int, int], deadline: float) -> Geometry:
        remaining(deadline)
        window = self.driver.get_window_rect()
        remaining(deadline)
        viewport = self.driver.execute_script("mobile: viewportRect")
        remaining(deadline)
        geometry = Geometry(
            size,
            Bounds(window["x"], window["y"], window["width"], window["height"]),
            Bounds(
                viewport["left"], viewport["top"], viewport["width"], viewport["height"]
            ),
            self.driver.orientation,
        )
        geometry.validate()
        return geometry

    def capture(self, deadline: float) -> Frame:
        remaining(deadline)
        package = self.driver.current_package
        self.policy.check_package(package)
        remaining(deadline)
        png = self.driver.get_screenshot_as_png()
        with Image.open(BytesIO(png)) as image:
            geometry = self.geometry(image.size, deadline)
            area = geometry.viewport
            preview = image.crop(
                (area.x, area.y, area.x + area.width, area.y + area.height)
            )
            digest = (
                preview.convert("L").resize((36, 64), Image.Resampling.BOX).tobytes()
            )
        return Frame(png, geometry, package, digest)

    def require_editable_focus(self) -> None:
        element = self.driver.switch_to.active_element
        if (
            element.get_attribute("className") != "android.widget.EditText"
            or element.get_attribute("password") == "true"
            or element.get_attribute("focused") != "true"
        ):
            raise PolicyViolation("Text and Enter require a focused non-password input")

    def execute(self, action: Action, frame: Frame, deadline: float) -> None:
        remaining(deadline)
        self.policy.check_package(self.driver.current_package)
        geometry = self.geometry(frame.geometry.size, deadline)
        if geometry != frame.geometry:
            raise PolicyViolation("Touch viewport changed during inference")
        points = self.policy.points(action, geometry)
        if isinstance(action, InputText) or action.action_type == "keyboard_enter":
            self.require_editable_focus()
        remaining(deadline)
        if isinstance(action, Tap):
            x, y = points[0]
            self.driver.execute_script(
                TAP_GESTURES[action.action_type], {"x": x, "y": y}
            )
        elif isinstance(action, Drag):
            (x, y), (end_x, end_y) = points
            self.driver.execute_script(
                "mobile: dragGesture",
                {"startX": x, "startY": y, "endX": end_x, "endY": end_y},
            )
        elif isinstance(action, Scroll):
            viewport = geometry.viewport
            self.driver.execute_script(
                "mobile: scrollGesture",
                {
                    "left": viewport.x,
                    "top": viewport.y,
                    "width": viewport.width,
                    "height": viewport.height,
                    "direction": action.direction,
                    "percent": 0.6,
                },
            )
        elif isinstance(action, InputText):
            if (
                self.driver.execute_script("mobile: type", {"text": action.text})
                is not True
            ):
                raise RuntimeError("UiAutomator2 did not confirm text input")
        elif action.action_type == "navigate_back":
            self.driver.back()
        elif action.action_type in {"navigate_home", "keyboard_enter"}:
            keycode = 3 if action.action_type == "navigate_home" else 66
            self.driver.execute_script("mobile: pressKey", {"keycode": keycode})

    def settle(self, before: Frame, deadline: float, *, waiting: bool = False) -> Frame:
        stop_at = min(deadline, monotonic() + self.settings.settle_timeout_seconds)
        previous = before
        changed = False
        while monotonic() < stop_at:
            sleep(
                min(self.settings.poll_interval_seconds, max(0, stop_at - monotonic()))
            )
            previous_frame = previous
            previous = self.capture(deadline)
            changed = changed or not before.resembles(previous)
            if changed and previous_frame.resembles(previous):
                break
            if (
                waiting
                and previous_frame is not before
                and previous_frame.resembles(previous)
            ):
                break
        return previous
