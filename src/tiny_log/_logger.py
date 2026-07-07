from __future__ import annotations

from contextlib import ContextDecorator
from contextvars import ContextVar, Token
from dataclasses import dataclass, field
from datetime import datetime
from functools import wraps
from pathlib import Path
from typing import Any, Callable, ParamSpec, TextIO, TypeVar, overload
import copy
import re
import sys

DEFAULT_SCOPE = "libbpf-mcu"
RESET = "\033[0m"
COLORS = {"red":"\033[31m","green":"\033[32m","yellow":"\033[33m","blue":"\033[34m","magenta":"\033[35m","cyan":"\033[36m","white":"\033[37m","light_gray":"\033[37m","default":""}
LEVEL_COLORS = {"INFO":"blue","DEBUG":"cyan","ERROR":"red","WARNING":"yellow"}
P = ParamSpec("P")
R = TypeVar("R")


def _default_fmt(name: str) -> str:
    return {"level":"[{level}]","scope":"[{scope}]","timestamp":"{timestamp}","context":"{context}"}.get(name, f"{{{name}}}")


@dataclass
class LogBlock:
    name: str
    fmt: str | None = None
    color: str | None = None
    enabled: bool = True
    text: str | None = None

    def clone(self) -> LogBlock:
        return copy.deepcopy(self)

    def render(self, values: dict[str, Any]) -> str:
        if not self.enabled:
            return ""
        raw = self.text or "" if self.name == "text" else (self.fmt or _default_fmt(self.name)).format(**values)
        color = values["level_color"] if self.color == "level" else self.color
        ansi = COLORS.get(color or "default", color or "")
        return f"{ansi}{raw}{RESET}" if ansi else raw

    def formula_token(self) -> str:
        if self.name == "text":
            token = f"text({(self.text or '').replace(')', r'\)')})"
        else:
            token = f"{self.color}({self.name})" if self.color else self.name
            if self.fmt and self.fmt != _default_fmt(self.name):
                token = f"{token}{{{self.fmt}}}"
        return f"disabled({token})" if not self.enabled else token


@dataclass
class LogFormat:
    blocks: list[LogBlock] = field(default_factory=list)

    @classmethod
    def default(cls) -> LogFormat:
        return cls([LogBlock("level", color="level"), LogBlock("scope", color="green"), LogBlock("text", text=" "), LogBlock("timestamp", color="light_gray"), LogBlock("text", text=" : "), LogBlock("context")])

    @classmethod
    def from_formula(cls, formula: str) -> LogFormat:
        if not formula.isascii():
            raise ValueError("Formulaic style only accepts ASCII English strings.")
        return cls([_parse_token(token) for token in _split_formula(formula)])

    def clone(self) -> LogFormat:
        return LogFormat([block.clone() for block in self.blocks])

    def render(self, level: str, scope: str, context: Any) -> str:
        values = {"level":level,"level_lower":level.lower(),"scope":scope,"timestamp":datetime.now().isoformat(timespec="seconds"),"context":context,"level_color":LEVEL_COLORS[level]}
        return "".join(block.render(values) for block in self.blocks)

    def to_formula(self) -> str:
        return " ".join(block.formula_token() for block in self.blocks)

    def disable_block(self, name: str) -> LogFormat:
        return self._set(name, "enabled", False)

    def enable_block(self, name: str) -> LogFormat:
        return self._set(name, "enabled", True)

    def set_block_color(self, name: str, color: str | None) -> LogFormat:
        return self._set(name, "color", color)

    def set_block_format(self, name: str, fmt: str) -> LogFormat:
        return self._set(name, "fmt", fmt)

    def add_block_after(self, after: str, block: LogBlock | str, *, text: str | None = None, fmt: str | None = None, color: str | None = None) -> LogFormat:
        new = block if isinstance(block, LogBlock) else LogBlock(block, fmt=fmt, color=color, text=text)
        for idx, old in enumerate(self.blocks):
            if old.name == after:
                self.blocks.insert(idx + 1, new)
                return self
        self.blocks.append(new)
        return self

    def remove_block(self, name: str) -> LogFormat:
        self.blocks = [block for block in self.blocks if block.name != name]
        return self

    def _set(self, name: str, attr: str, value: Any) -> LogFormat:
        for block in self.blocks:
            if block.name == name:
                setattr(block, attr, value)
        return self


@dataclass
class _Settings:
    scope: str | None = None
    fmt: LogFormat = field(default_factory=LogFormat.default)

    def merge(self, other: _Settings | None) -> _Settings:
        merged = _Settings(self.scope, self.fmt.clone())
        if other is None:
            return merged
        if other.scope is not None:
            merged.scope = other.scope
        merged.fmt = other.fmt.clone()
        return merged


_current: ContextVar[_Settings] = ContextVar("tiny_log_settings", default=_Settings(DEFAULT_SCOPE))


def _split_formula(formula: str) -> list[str]:
    out, cur, depth = [], [], 0
    for char in formula.strip():
        depth += 1 if char == "(" else -1 if char == ")" and depth else 0
        if char.isspace() and depth == 0:
            if cur:
                out.append("".join(cur)); cur = []
        else:
            cur.append(char)
    if cur:
        out.append("".join(cur))
    return out


def _parse_token(token: str) -> LogBlock:
    enabled = not (token.startswith("disabled(") and token.endswith(")"))
    token = token[9:-1] if not enabled else token
    fmt = None
    match = re.fullmatch(r"(.+)\{(.+)\}", token)
    if match:
        token, fmt = match.groups()
    if token.startswith("text(") and token.endswith(")"):
        return LogBlock("text", text=token[5:-1].replace("\\)", ")"), enabled=enabled)
    match = re.fullmatch(r"([A-Za-z_][A-Za-z0-9_]*)\(([A-Za-z_][A-Za-z0-9_]*)\)", token)
    if match:
        color, name = match.groups()
        return LogBlock(name, fmt=fmt, color=color, enabled=enabled)
    if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", token):
        return LogBlock(token, fmt=fmt, enabled=enabled)
    raise ValueError(f"Invalid formula token: {token!r}")


def _make_settings(scope: str | None = None, formula: str | None = None, fmt: LogFormat | None = None, disabled_blocks: list[str] | None = None, colors: dict[str, str | None] | None = None, formats: dict[str, str] | None = None) -> _Settings | None:
    log_format = LogFormat.from_formula(formula) if formula else fmt.clone() if fmt else None
    if log_format is None and any([disabled_blocks, colors, formats]):
        log_format = _current.get().fmt.clone()
    if log_format:
        for name in disabled_blocks or []:
            log_format.disable_block(name)
        for name, color in (colors or {}).items():
            log_format.set_block_color(name, color)
        for name, block_fmt in (formats or {}).items():
            log_format.set_block_format(name, block_fmt)
    return None if scope is None and log_format is None else _Settings(scope, log_format or _current.get().fmt.clone())


class Logger:
    def __init__(self, *, console: str | None = "stdout", info: str | None = None, debug: str | None = None, error: str | None = None, warning: str | None = None, scope: str | None = None, formula: str | None = None, fmt: LogFormat | None = None) -> None:
        self.console = console
        self.level_files = {"INFO": info, "DEBUG": debug, "ERROR": error, "WARNING": warning}
        self._has_scope = scope is not None
        self._has_format = formula is not None or fmt is not None
        self.settings = _Settings(scope, LogFormat.from_formula(formula) if formula else fmt.clone() if fmt else LogFormat.default())

    @property
    def blocks(self) -> list[LogBlock]:
        return self.settings.fmt.blocks

    def set_console(self, console: str | None) -> Logger: self.console = console; return self
    def set_output(self, level: str, path: str | None) -> Logger: self.level_files[level.upper()] = path; return self
    def set_scope(self, scope: str | None) -> Logger: self.settings.scope = scope; self._has_scope = scope is not None; return self
    def set_formula(self, formula: str) -> Logger: self.settings.fmt = LogFormat.from_formula(formula); self._has_format = True; return self
    def set_format(self, fmt: LogFormat) -> Logger: self.settings.fmt = fmt.clone(); self._has_format = True; return self
    def disable_block(self, name: str) -> Logger: self.settings.fmt.disable_block(name); self._has_format = True; return self
    def enable_block(self, name: str) -> Logger: self.settings.fmt.enable_block(name); self._has_format = True; return self
    def set_block_color(self, name: str, color: str | None) -> Logger: self.settings.fmt.set_block_color(name, color); self._has_format = True; return self
    def set_block_format(self, name: str, fmt: str) -> Logger: self.settings.fmt.set_block_format(name, fmt); self._has_format = True; return self
    def add_block_after(self, after: str, block: LogBlock | str, **kwargs: Any) -> Logger: self.settings.fmt.add_block_after(after, block, **kwargs); self._has_format = True; return self
    def to_formula(self) -> str: return self.settings.fmt.to_formula()
    def set_info(self, path: str | None) -> Logger: return self.set_output("INFO", path)
    def set_debug(self, path: str | None) -> Logger: return self.set_output("DEBUG", path)
    def set_error(self, path: str | None) -> Logger: return self.set_output("ERROR", path)
    def set_warning(self, path: str | None) -> Logger: return self.set_output("WARNING", path)
    def info(self, context: Any, **kwargs: Any) -> None: self._log("INFO", context, **kwargs)
    def debug(self, context: Any, **kwargs: Any) -> None: self._log("DEBUG", context, **kwargs)
    def error(self, context: Any, **kwargs: Any) -> None: self._log("ERROR", context, **kwargs)
    def warning(self, context: Any, **kwargs: Any) -> None: self._log("WARNING", context, **kwargs)

    def _log(self, level: str, context: Any, *, scope: str | None = None, formula: str | None = None, fmt: LogFormat | None = None, disabled_blocks: list[str] | None = None, colors: dict[str, str | None] | None = None, formats: dict[str, str] | None = None, file: TextIO | None = None) -> None:
        builder_settings = _Settings(
            self.settings.scope if self._has_scope else None,
            self.settings.fmt if self._has_format else _current.get().fmt,
        ) if (self._has_scope or self._has_format) else None
        settings = _current.get().merge(builder_settings).merge(_make_settings(scope, formula, fmt, disabled_blocks, colors, formats))
        line = settings.fmt.render(level, settings.scope or DEFAULT_SCOPE, context)
        self._write(level, line, file)

    def _write(self, level: str, line: str, file: TextIO | None) -> None:
        if file is not None:
            print(line, file=file); return
        if self.console == "stdout": print(line, file=sys.stdout)
        elif self.console == "stderr": print(line, file=sys.stderr)
        if self.level_files.get(level):
            target = Path(self.level_files[level] or "").expanduser()
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("a", encoding="utf-8") as output:
                print(line, file=output)


class LogBuilder(Logger):
    pass


_default_logger = Logger()

def info(context: Any, **kwargs: Any) -> None: _default_logger.info(context, **kwargs)
def debug(context: Any, **kwargs: Any) -> None: _default_logger.debug(context, **kwargs)
def error(context: Any, **kwargs: Any) -> None: _default_logger.error(context, **kwargs)
def warning(context: Any, **kwargs: Any) -> None: _default_logger.warning(context, **kwargs)


class _Scope(ContextDecorator):
    def __init__(self, scope: str | None = None, **kwargs: Any) -> None:
        self.local = _make_settings(scope, **kwargs) or _Settings()
        self._token: Token[_Settings] | None = None

    def __enter__(self) -> _Scope:
        self._token = _current.set(_current.get().merge(self.local))
        return self

    def __exit__(self, *exc: object) -> None:
        if self._token is not None:
            _current.reset(self._token); self._token = None

    def __call__(self, func: Callable[P, R]) -> Callable[P, R]:
        @wraps(func)
        def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
            with _Scope(self.local.scope, fmt=self.local.fmt):
                return func(*args, **kwargs)
        setattr(wrapper, "__tiny_log_scope__", self.local.scope)
        setattr(wrapper, "__tiny_log_format__", self.local.fmt.clone())
        return wrapper


@overload
def set_scope(scope: str | None = None, **kwargs: Any) -> _Scope: ...
@overload
def set_scope(scope: str | None, func: Callable[P, R], **kwargs: Any) -> Callable[P, R]: ...
def set_scope(scope: str | None = None, func: Callable[P, R] | None = None, **kwargs: Any) -> _Scope | Callable[P, R]:
    manager = _Scope(scope, **kwargs)
    return manager if func is None else manager(func)


log_scope = set_scope
