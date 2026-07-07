from io import StringIO

import pytest

from tiny_log import LogBuilder, LogFormat, Logger, debug, error, info, set_scope, warning


def _capture(call):
    output = StringIO()
    call(output)
    return output.getvalue()


# The default API should be useful without any initialization. This test documents
# the expected baseline output shape: colored level, colored default scope,
# colored timestamp, separator, and user context.
def test_default_scope_and_level_format():
    line = _capture(lambda output: info("boot", file=output))

    assert "\033[34m[INFO]\033[0m" in line
    assert "\033[32m[libbpf-mcu]\033[0m" in line
    assert "\033[37m" in line
    assert " : boot" in line


# Each shortcut function maps to a stable level name and color. This lets users
# visually scan terminal output while keeping the same default format.
def test_level_colors():
    assert "\033[36m[DEBUG]\033[0m" in _capture(lambda output: debug("x", file=output))
    assert "\033[31m[ERROR]\033[0m" in _capture(lambda output: error("x", file=output))
    assert "\033[33m[WARNING]\033[0m" in _capture(lambda output: warning("x", file=output))


# Per-call keyword options are the most local form of configuration. A common
# usage is tagging one special message without changing the surrounding scope.
def test_scope_keyword_overrides_current_scope():
    line = _capture(lambda output: info("boot", scope="explicit", file=output))

    assert "\033[32m[explicit]\033[0m" in line


# Context scopes behave like nested runtime regions: parent scope applies first,
# current scope overrides it, and leaving the block restores the previous output.
def test_context_scope_affects_nested_logs_and_restores_parent():
    output = StringIO()

    info("root", file=output)
    with set_scope("outer"):
        info("outer", file=output)
        with set_scope("inner"):
            info("inner", file=output)
        info("outer-again", file=output)
    info("root-again", file=output)

    lines = output.getvalue().splitlines()
    assert "[libbpf-mcu]" in lines[0]
    assert "[outer]" in lines[1]
    assert "[inner]" in lines[2]
    assert "[outer]" in lines[3]
    assert "[libbpf-mcu]" in lines[4]


# Decorator usage is intended for function-level logging policy. It should beat
# an outer/file-like scope while the function runs, then return to the parent.
def test_decorator_scope_overrides_parent_scope_inside_function():
    output = StringIO()

    @set_scope("function")
    def run() -> None:
        info("function-body", file=output)

    with set_scope("file"):
        info("before", file=output)
        run()
        info("after", file=output)

    lines = output.getvalue().splitlines()
    assert "[file]" in lines[0]
    assert "[function]" in lines[1]
    assert "[file]" in lines[2]


# The wrapper exposes metadata so callers can introspect the effective function
# policy. This is useful for tooling and future integrations.
def test_function_scope_attribute_is_set():
    @set_scope("function")
    def run() -> None:
        pass

    assert getattr(run, "__tiny_log_scope__") == "function"


# Formulaic style is a compact English-only string for defining the block order,
# colors, and text separators. This example removes timestamp and uses a custom
# visible arrow between scope and context.
def test_formulaic_style_changes_function_output():
    line = _capture(lambda output: info("ready", formula="level text(->) green(scope) text(:) context", file=output))

    assert "[INFO]" in line
    assert "->" in line
    assert "[libbpf-mcu]" in line
    assert ":ready" in line
    assert "\033[37m" not in line


# Formula strings intentionally reject non-ASCII text so the mini-language stays
# simple and predictable. User log context can still contain any text.
def test_formulaic_style_accepts_only_english_ascii_formula():
    with pytest.raises(ValueError):
        info("ok", formula="level text(你好) context", file=StringIO())


# Functional style edits the default block list one operation at a time. Here the
# output keeps the default structure but hides timestamp and recolors scope.
def test_functional_style_changes_context_output():
    output = StringIO()

    with set_scope("driver", disabled_blocks=["timestamp"], colors={"scope": "magenta"}):
        info("init", file=output)

    line = output.getvalue()
    assert "\033[35m[driver]\033[0m" in line
    assert "\033[37m" not in line
    assert "init" in line


# The builder object owns its own configuration. Logs emitted through module-level
# functions do not inherit builder settings, but builder logs still see parent and
# current scopes before applying builder-level overrides.
def test_builder_configuration_isolated_from_module_functions():
    output = StringIO()
    log = LogBuilder(console=None).set_scope("builder").disable_block("timestamp")

    with set_scope("parent"):
        info("module", file=output)
        log.info("builder", file=output)

    module_line, builder_line = output.getvalue().splitlines()
    assert "[parent]" in module_line
    assert "[builder]" in builder_line
    assert "\033[37m" in module_line
    assert "\033[37m" not in builder_line


# Function-call options have the highest precedence. They can override builder
# configuration for a single message without mutating the builder itself.
def test_function_options_override_builder_settings():
    output = StringIO()
    log = Logger(console=None, scope="builder")

    log.info("one", scope="call", disabled_blocks=["timestamp"], file=output)

    line = output.getvalue()
    assert "[call]" in line
    assert "\033[37m" not in line


# The builder can also target files, similar in spirit to the tinylog package.
# Console can be disabled while individual levels are appended to log files.
def test_logger_writes_level_to_file(tmp_path):
    target = tmp_path / "info.log"
    log = Logger(console=None, info=str(target))

    log.info("saved")

    assert "saved" in target.read_text(encoding="utf-8")


# The block list is intentionally array-like and inspectable. Functional changes
# can be exported back to the formulaic style string for documentation or reuse.
def test_functional_format_can_export_formula():
    fmt = LogFormat.default().disable_block("timestamp").set_block_color("scope", "magenta")
    log = LogBuilder(console=None).set_format(fmt)

    assert "disabled(light_gray(timestamp))" in log.to_formula()
    assert "magenta(scope)" in log.to_formula()
