"""Custom Textual widgets for the Diary TUI."""
from collections import deque
from textual.widgets import Input
from textual.binding import Binding


class HistoryInput(Input):
    """An Input widget with command history navigation (Ctrl+P / Ctrl+N)."""

    BINDINGS = [
        Binding("ctrl+p", "history_prev", "上一条", show=False),
        Binding("ctrl+n", "history_next", "下一条", show=False),
    ]

    def __init__(self, *args, history: deque = None, **kwargs):
        super().__init__(*args, **kwargs)
        self.history: deque = history if history is not None else deque(maxlen=100)
        self._history_cursor: int = -1
        self._draft: str = ""

    def commit(self, text: str) -> None:
        """Record a submitted message and reset cursor."""
        if text.strip():
            self.history.append(text)
        self._history_cursor = -1
        self._draft = ""

    def action_history_prev(self) -> None:
        """Go back in input history."""
        if not self.history:
            return
        if self._history_cursor == -1:
            self._draft = self.value
            self._history_cursor = 0
        elif self._history_cursor < len(self.history) - 1:
            self._history_cursor += 1
        else:
            return
        self.value = self.history[-(self._history_cursor + 1)]
        self.cursor_position = len(self.value)

    def action_history_next(self) -> None:
        """Go forward in input history."""
        if self._history_cursor == -1:
            return
        if self._history_cursor > 0:
            self._history_cursor -= 1
            self.value = self.history[-(self._history_cursor + 1)]
        else:
            self._history_cursor = -1
            self.value = self._draft
        self.cursor_position = len(self.value) if self.value else 0

    def _on_key(self, event) -> None:
        """Intercept keys: reset history cursor on any editing key press."""
        editing_keys = {
            "backspace", "delete", "home", "end",
            "left", "right", "character",
        }
        if self._history_cursor != -1 and event.key in editing_keys:
            self._history_cursor = -1
            self._draft = ""
        super()._on_key(event)
