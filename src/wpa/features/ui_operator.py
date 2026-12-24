"""Operate an arbitrary Windows application interface.

Strategy (most reliable first):
1. UI Automation via pywinauto — find controls by their visible text/type
   inside a named window and click/type into them. This is how a human
   perceives the app, so it survives layout changes better than pixels.
2. Keyboard input to the focused window as a fallback.

Every mutating action is validated against an allow-list of action types
and should be routed through WPA's confirmation flow (see RISKY_TOOLS).
Coordinates are deliberately not part of the public API: clicking blind
x/y points is the main way desktop agents break things.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol

ALLOWED_ACTIONS = {"focus_window", "click", "type_text", "press_keys", "list_controls"}
# Key chords that can destroy work or bypass the agent's own safeguards.
BLOCKED_KEYS = {"%{f4}", "^w", "+{delete}"}


@dataclass
class UIAction:
    action: str
    window_title: str = ""
    control_text: str = ""
    control_type: str = ""  # e.g. Button, Edit, MenuItem, CheckBox
    text: str = ""
    keys: str = ""

    def validate(self) -> None:
        if self.action not in ALLOWED_ACTIONS:
            raise ValueError(f"Unsupported UI action: {self.action}")
        if self.action in {"focus_window", "click", "list_controls"} and not self.window_title:
            raise ValueError(f"{self.action} needs a window_title")
        if self.action == "click" and not self.control_text:
            raise ValueError("click needs control_text (the visible label)")
        if self.action == "type_text" and not self.text:
            raise ValueError("type_text needs text")
        if self.action == "press_keys":
            if not self.keys:
                raise ValueError("press_keys needs keys, e.g. '{ENTER}' or '^s'")
            if self.keys.lower() in BLOCKED_KEYS:
                raise ValueError(f"Key chord {self.keys!r} is blocked for safety")


@dataclass
class UIResult:
    ok: bool
    message: str
    controls: list[str] = field(default_factory=list)


class UIBackend(Protocol):
    def perform(self, action: UIAction) -> UIResult: ...


class PyWinAutoBackend:
    """Real backend for Windows. Imports pywinauto lazily."""

    def __init__(self, timeout: float = 10.0):
        self.timeout = timeout

    def _window(self, title: str):
        try:
            from pywinauto import Desktop
        except ImportError as exc:
            raise RuntimeError(
                "UI operation needs Windows + pywinauto (pip install pywinauto)."
            ) from exc
        # Enumerate instead of Desktop.window(title_re=...): that raises
        # when several windows match (e.g. two Notepad windows), which is
        # normal on a real desktop. Pick the best match instead.
        import time

        deadline = time.time() + self.timeout
        while True:
            matches = [
                w for w in Desktop(backend="uia").windows()
                if title.lower() in w.window_text().lower() and w.is_visible()
            ]
            if matches:
                exact = [w for w in matches
                         if w.window_text().lower().startswith(title.lower())]
                return (exact or matches)[0]
            if time.time() >= deadline:
                raise RuntimeError(f"No visible window matching '{title}'.")
            time.sleep(0.5)

    def perform(self, action: UIAction) -> UIResult:
        action.validate()
        try:
            if action.action == "type_text":
                from pywinauto.keyboard import send_keys

                # type_keys treats {}^+% specially; escape by sending literally.
                send_keys(action.text, with_spaces=True, pause=0.01)
                return UIResult(True, f"Typed {len(action.text)} characters.")
            if action.action == "press_keys":
                from pywinauto.keyboard import send_keys

                send_keys(action.keys)
                return UIResult(True, f"Pressed {action.keys}.")

            window = self._window(action.window_title)
            if action.action == "focus_window":
                window.set_focus()
                return UIResult(True, f"Focused '{window.window_text()}'.")
            if action.action == "list_controls":
                names = [
                    f"{c.friendly_class_name()}: {c.window_text()}"
                    for c in window.descendants()
                    if c.window_text().strip()
                ]
                return UIResult(True, f"{len(names)} controls found in '{window.window_text()}'.", names[:80])
            if action.action == "click":
                criteria = {"title": action.control_text}
                if action.control_type:
                    criteria["control_type"] = action.control_type
                control = window.child_window(**criteria)
                control.wait("visible enabled", timeout=self.timeout)
                control.click_input()
                return UIResult(
                    True,
                    f"Clicked '{action.control_text}' in '{action.window_title}'.",
                )
        except Exception as exc:
            return UIResult(False, f"UI action failed: {exc}")
        return UIResult(False, "Unhandled UI action.")


def operate_ui(action: UIAction, backend: UIBackend | None = None) -> UIResult:
    return (backend or PyWinAutoBackend()).perform(action)
