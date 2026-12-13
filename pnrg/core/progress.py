from __future__ import annotations

import sys
from typing import Any, Callable

try:
    from tqdm.auto import tqdm
except Exception:  # pragma: no cover - tqdm should normally exist
    tqdm = None


class ProgressHandle:
    def __init__(self, total: int, desc: str):
        self._bar = None
        if tqdm is not None:
            self._bar = tqdm(
                total=total,
                desc=desc,
                dynamic_ncols=True,
                leave=True,
                disable=not sys.stderr.isatty(),
            )

    def update(self, count: int = 1) -> None:
        if self._bar is not None:
            self._bar.update(count)

    def set_postfix_str(self, text: str) -> None:
        if self._bar is not None:
            self._bar.set_postfix_str(text, refresh=False)

    def close(self) -> None:
        if self._bar is not None:
            self._bar.close()

    def __enter__(self) -> "ProgressHandle":
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        self.close()


def create_progress(total: int, desc: str) -> ProgressHandle:
    return ProgressHandle(total=total, desc=desc)


def sample_step_total(layers: list[int]) -> int:
    return 2 + len(layers)


def make_sample_progress_callback(
    progress: ProgressHandle,
    *,
    prompt_index: int,
    prompt_total: int,
    context_label: str | None = None,
    probe_name: str = "layer",
) -> Callable[[str, int | float | None], None]:
    def _callback(step_type: str, probe_value: int | float | None = None) -> None:
        parts = [f"prompt={prompt_index}/{prompt_total}", f"step={step_type}"]
        if probe_value is not None:
            parts.append(f"{probe_name}={probe_value}")
        if context_label:
            parts.insert(0, context_label)
        progress.set_postfix_str(" | ".join(parts))
        progress.update(1)

    return _callback
