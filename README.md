# tiny-log

A tiny colored logging library for Python.

Default output shape:

```text
[LEVEL][scope] timestamp : context
```

In ANSI-capable terminals, the level, scope, and timestamp blocks are colored.
The default scope is `default`.

Chinese documentation is available in [README.zh.md](README.zh.md).

## Inspiration

The `Logger(console="stdout", info="~/test.log")` style of routing logs to the console and level-specific files is inspired by the concise interface of [tinylog](https://pypi.org/project/tinylog/)(GPLv3+). This project focuses on composable scopes, function-level overrides, and two format configuration styles.

## Pixi

```bash
pixi install
pixi run test
```

## Usage styles

### 1. Zero-initialization module functions

Use this style for scripts and library internals that need logging without setup.

```python
from tiny_log import debug, error, info, warning

info("system boot")
debug("loading config")
warning("using fallback config")
error("failed to open device")

info("one message uses another scope", scope="probe")
info("hide timestamp once", disabled_blocks=["timestamp"])
```

Example output:

```text
[INFO][default] 2026-07-07T12:00:00 : system boot
[DEBUG][default] 2026-07-07T12:00:00 : loading config
[WARNING][default] 2026-07-07T12:00:00 : using fallback config
[ERROR][default] 2026-07-07T12:00:00 : failed to open device
[INFO][probe] 2026-07-07T12:00:00 : one message uses another scope
[INFO][default]  : hide timestamp once
```

### 2. `set_scope()` contexts and decorators

`set_scope()` can configure a runtime region or decorate a function.

```python
from tiny_log import info, set_scope

@set_scope("sensor", disabled_blocks=["timestamp"])
def read_sensor() -> None:
    info("read start")
    info("read done")

with set_scope("main"):
    info("before read")
    read_sensor()
    info("after read")
```

Example output:

```text
[INFO][main] 2026-07-07T12:00:00 : before read
[INFO][sensor]  : read start
[INFO][sensor]  : read done
[INFO][main] 2026-07-07T12:00:00 : after read
```

For file-level behavior, wrap the file entry logic or decorate the entry function.

```python
from tiny_log import info, set_scope

with set_scope("startup"):
    info("load config")
    info("start services")
```

```python
from tiny_log import info, set_scope

@set_scope("startup")
def main() -> None:
    info("load config")
    info("start services")

main()
```

### 3. `LogBuilder` / `Logger`

Use builders when you want a logger object with fixed output targets or format policy.

```python
from tiny_log import LogBuilder

log = (
    LogBuilder(console="stdout", info="~/test.log")
    .set_scope("service")
    .disable_block("timestamp")
    .set_block_color("scope", "magenta")
)

log.info("service init")
```

You can also instantiate `Logger` directly.

```python
from tiny_log import Logger

log = Logger(console="stdout", info="~/test.log")
log.info("this goes to stdout and ~/test.log")
```

`console` accepts:

- `"stdout"`
- `"stderr"`
- `None`, which disables console output and only writes to configured files

Level-specific file parameters are `info=...`, `debug=...`, `warning=...`, and `error=...`.

## Configuration precedence

For one log call, settings are merged in this order. Later entries win.

1. Parent scope
2. Current scope
3. Builder
4. Per-call function arguments

Logs emitted through module-level functions do not inherit builder settings.

```python
from tiny_log import LogBuilder, info, set_scope

log = LogBuilder(console=None).set_scope("builder").disable_block("timestamp")

with set_scope("parent"):
    info("module function")
    log.info("builder function")
    log.info("one call", scope="call")
```

## Formulaic style

Formulaic style uses one ASCII English string to define block order, colors, fixed text, and block formats. The formula must be ASCII; the log context can contain any text.

Available blocks:

- `level`
- `scope`
- `timestamp`
- `context`
- `text(...)`

Available colors: `red`, `green`, `yellow`, `blue`, `magenta`, `cyan`, `white`, `light_gray`, `default`, and `level`.

```python
from tiny_log import LogBuilder, info, set_scope

info("ready", formula="level text(->) green(scope) text(:) context")

with set_scope("worker", formula="yellow(level) text( ) scope text( :: ) context"):
    info("started")

log = LogBuilder(console="stdout", formula="level text( ) scope text( - ) context")
log.info("from builder")
```

Example output:

```text
[INFO]->[default]:ready
[INFO] [worker] :: started
[INFO] [default] - from builder
```

## Functional style

Functional style modifies the default block list step by step. Module functions, `set_scope()`, `Logger`, and `LogBuilder` support the same concepts.

Disable a block:

```python
from tiny_log import info

info("no timestamp", disabled_blocks=["timestamp"])
```

Change a block color:

```python
from tiny_log import info

info("magenta scope", colors={"scope": "magenta"})
```

Change a block format:

```python
from tiny_log import info

info("lower level", formats={"level": "<{level_lower}>"})
```

Use the array-like block interface:

```python
from tiny_log import LogBlock, LogBuilder, LogFormat

fmt = LogFormat.default()
fmt.disable_block("timestamp")
fmt.set_block_color("scope", "magenta")
fmt.add_block_after("scope", LogBlock("text", text=" => "))

log = LogBuilder(console="stdout").set_format(fmt)
log.info("ready")

print(log.to_formula())
```

`to_formula()` exports the functional configuration as a formula string.
