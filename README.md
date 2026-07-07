# tiny-log

一个极小的彩色日志库。默认作用域为 `libbpf-mcu`，默认输出格式为：

```text
[LEVEL][scope] timestamp : context
```

终端中会带 ANSI 颜色：日志等级使用等级颜色，`scope` 使用绿色，`timestamp` 使用浅灰色。

## Inspiration

`Logger(console="stdout", info="~/test.log")` 这一类按等级输出到控制台或文件的接口，借鉴了 [tinylog](https://pypi.org/project/tinylog/) 的简洁思路。本项目不是该包的拷贝，核心重点是可组合的作用域、函数级覆盖、以及公式式/函数式两套日志格式配置接口。

## Pixi

```bash
pixi install
pixi run test
```

## 三种使用方式

### 1. 零初始化函数式使用

适合小脚本或库内部直接打印日志：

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
[INFO][libbpf-mcu] 2026-07-07T12:00:00 : system boot
[DEBUG][libbpf-mcu] 2026-07-07T12:00:00 : loading config
[WARNING][libbpf-mcu] 2026-07-07T12:00:00 : using fallback config
[ERROR][libbpf-mcu] 2026-07-07T12:00:00 : failed to open device
[INFO][probe] 2026-07-07T12:00:00 : one message uses another scope
[INFO][libbpf-mcu]  : hide timestamp once
```

### 2. `set_scope()` 上下文和装饰器

`set_scope()` 可以影响一个运行区域，也可以作为函数装饰器使用：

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

文件级作用域可以把文件入口逻辑放进顶层作用域块，或装饰该文件的入口函数：

```python
from tiny_log import info, set_scope

with set_scope("board.startup"):
    info("clock init")
    info("gpio init")
```

```python
from tiny_log import info, set_scope

@set_scope("board.startup")
def main() -> None:
    info("clock init")
    info("gpio init")

main()
```

### 3. `LogBuilder` / `Logger` 构建器使用

适合创建带固定输出目标和固定格式策略的 logger：

```python
from tiny_log import LogBuilder

log = (
    LogBuilder(console="stdout", info="~/test.log")
    .set_scope("driver")
    .disable_block("timestamp")
    .set_block_color("scope", "magenta")
)

log.info("driver init")
```

也可以直接用 `Logger`：

```python
from tiny_log import Logger

log = Logger(console="stdout", info="~/test.log")
log.info("this goes to stdout and ~/test.log")
```

`console` 可选值：

- `"stdout"`：输出到标准输出
- `"stderr"`：输出到标准错误
- `None`：不输出到控制台，只输出到配置的文件

等级文件参数：`info=...`、`debug=...`、`warning=...`、`error=...`。对应等级日志会追加写入对应文件。

## 配置优先级

一次日志输出会按以下顺序合并设置，越靠后优先级越高：

1. 父作用域设置
2. 当前作用域设置
3. 构建器设置
4. 单次函数调用参数，也就是函数属性/调用属性

注意：不通过构建器对象发出的日志，不会继承构建器设置。

```python
from io import StringIO
from tiny_log import LogBuilder, info, set_scope

log = LogBuilder(console=None).set_scope("builder").disable_block("timestamp")

with set_scope("parent"):
    info("module function")       # scope 是 parent，仍有 timestamp
    log.info("builder function")  # scope 是 builder，没有 timestamp
    log.info("one call", scope="call")  # scope 是 call
```

## 修改日志形态：Formulaic style

Formulaic style 使用一条英文 ASCII 字符串描述块顺序、颜色、固定文本和格式。它只接受英文/ASCII 字符串；日志内容 `context` 本身不受这个限制。

默认结构等价于：

```text
level(scope color is dynamic) green(scope) text( ) light_gray(timestamp) text( : ) context
```

可用块：

- `level`：日志等级，例如 `INFO`
- `scope`：作用域
- `timestamp`：时间戳
- `context`：日志内容
- `text(...)`：固定文本

可用颜色：`red`、`green`、`yellow`、`blue`、`magenta`、`cyan`、`white`、`light_gray`、`default`、`level`。

示例：

```python
from tiny_log import info, set_scope, LogBuilder

info("ready", formula="level text(->) green(scope) text(:) context")

with set_scope("spi", formula="yellow(level) text( ) scope text( :: ) context"):
    info("transfer")

log = LogBuilder(console="stdout", formula="level text( ) scope text( - ) context")
log.info("from builder")
```

输出类似：

```text
[INFO]->[libbpf-mcu]:ready
[INFO] [spi] :: transfer
[INFO] [libbpf-mcu] - from builder
```

## 修改日志形态：函数式接口

函数式接口围绕默认结构逐步修改。模块函数、`set_scope()`、`Logger` / `LogBuilder` 都支持同一套概念。

### 禁用某个块

```python
from tiny_log import info

info("no timestamp", disabled_blocks=["timestamp"])
```

### 修改某个块的颜色

```python
from tiny_log import info

info("magenta scope", colors={"scope": "magenta"})
```

### 修改某个块的显示格式

```python
from tiny_log import info

info("lower level", formats={"level": "<{level_lower}>"})
```

### 使用数组式块接口

```python
from tiny_log import LogBlock, LogFormat, LogBuilder

fmt = LogFormat.default()
fmt.disable_block("timestamp")
fmt.set_block_color("scope", "magenta")
fmt.add_block_after("scope", LogBlock("text", text=" => "))

log = LogBuilder(console="stdout").set_format(fmt)
log.info("ready")

print(log.to_formula())
```

`to_formula()` 会导出当前函数式设定结果，例如：

```text
level magenta(scope) text( => ) text( ) disabled(light_gray(timestamp)) text( : ) context
```

你也可以直接查看和修改 `log.blocks`，它是 `LogBlock` 列表。
