# tiny-log

一个极小的 Python 彩色日志库。

默认输出形态：

```text
[LEVEL][scope] timestamp : context
```

在支持 ANSI 的终端中，日志等级、作用域和时间戳会带颜色。默认作用域是 `default`。

英文文档见 [README.md](README.md)。

## 灵感来源

`Logger(console="stdout", info="~/test.log")` 这种把日志路由到控制台和按等级文件的接口，借鉴了 [tinylog](https://pypi.org/project/tinylog/) 的简洁思路。本项目的重点是可组合作用域、函数级覆盖，以及公式式/函数式两套格式配置接口。

## Pixi

```bash
pixi install
pixi run test
```

## 三种使用方式

### 1. 零初始化模块函数

适合小脚本或库内部直接打印日志。

```python
from tiny_log import debug, error, info, warning

info("system boot")
debug("loading config")
warning("using fallback config")
error("failed to open device")

info("one message uses another scope", scope="probe")
info("hide timestamp once", disabled_blocks=["timestamp"])
```

输出类似：

```text
[INFO][default] 2026-07-07T12:00:00 : system boot
[DEBUG][default] 2026-07-07T12:00:00 : loading config
[WARNING][default] 2026-07-07T12:00:00 : using fallback config
[ERROR][default] 2026-07-07T12:00:00 : failed to open device
[INFO][probe] 2026-07-07T12:00:00 : one message uses another scope
[INFO][default]  : hide timestamp once
```

### 2. `set_scope()` 上下文和装饰器

`set_scope()` 可以配置一个运行区域，也可以作为函数装饰器使用。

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

输出类似：

```text
[INFO][main] 2026-07-07T12:00:00 : before read
[INFO][sensor]  : read start
[INFO][sensor]  : read done
[INFO][main] 2026-07-07T12:00:00 : after read
```

如果希望一个文件使用统一默认作用域，可以包裹文件入口逻辑，或装饰入口函数。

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

适合创建带固定输出目标或固定格式策略的 logger 对象。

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

也可以直接使用 `Logger`：

```python
from tiny_log import Logger

log = Logger(console="stdout", info="~/test.log")
log.info("this goes to stdout and ~/test.log")
```

`console` 可选值：

- `"stdout"`
- `"stderr"`
- `None`，表示不输出到控制台，只写入配置的文件

按等级配置文件输出的参数是 `info=...`、`debug=...`、`warning=...`、`error=...`。

## 配置优先级

一次日志输出会按以下顺序合并设置，越靠后优先级越高：

1. 父作用域
2. 当前作用域
3. 构建器
4. 单次函数调用参数

不通过构建器对象发出的日志，不会继承构建器设置。

```python
from tiny_log import LogBuilder, info, set_scope

log = LogBuilder(console=None).set_scope("builder").disable_block("timestamp")

with set_scope("parent"):
    info("module function")
    log.info("builder function")
    log.info("one call", scope="call")
```

## Formulaic style

Formulaic style 使用一条英文 ASCII 字符串定义块顺序、颜色、固定文本和块格式。公式字符串必须是 ASCII；日志内容 `context` 可以包含任意文本。

可用块：

- `level`
- `scope`
- `timestamp`
- `context`
- `text(...)`

可用颜色：`red`、`green`、`yellow`、`blue`、`magenta`、`cyan`、`white`、`light_gray`、`default`、`level`。

```python
from tiny_log import LogBuilder, info, set_scope

info("ready", formula="level text(->) green(scope) text(:) context")

with set_scope("worker", formula="yellow(level) text( ) scope text( :: ) context"):
    info("started")

log = LogBuilder(console="stdout", formula="level text( ) scope text( - ) context")
log.info("from builder")
```

输出类似：

```text
[INFO]->[default]:ready
[INFO] [worker] :: started
[INFO] [default] - from builder
```

## 函数式接口

函数式接口围绕默认块列表逐步修改。模块函数、`set_scope()`、`Logger` 和 `LogBuilder` 都支持同一套概念。

禁用某个块：

```python
from tiny_log import info

info("no timestamp", disabled_blocks=["timestamp"])
```

修改某个块的颜色：

```python
from tiny_log import info

info("magenta scope", colors={"scope": "magenta"})
```

修改某个块的显示格式：

```python
from tiny_log import info

info("lower level", formats={"level": "<{level_lower}>"})
```

使用数组式块接口：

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

`to_formula()` 可以把函数式配置导出为公式字符串。
