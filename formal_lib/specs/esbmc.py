# Author: Yiannis Charalambous

from dataclasses import replace

from formal_lib.specs.base import (
    ClaimRegexSpec,
    CounterexampleRegexSpec,
    ErrorLocationRegexSpec,
    IssueRegexSpec,
    StackTraceRegexSpec,
    deepest_first,
    format_match,
    missing_hint,
    try_patterns,
)
from formal_lib.version import Version, VersionRange

# A stack frame: "  <label> at <location>", label possibly with spaces
# ("operator long"). ESBMC prints the location as its file, line, column and
# function parts, each only when set, so it may be empty: "  G at " (a C++
# static initialiser's constructor). A frame ESBMC prints with no " at " (a nil
# location) is a bare label, indistinguishable from a description line, so it
# is read as one.
_FRAME_END = r" at (?:(?:file|line|column|function) [^\n]*)?$"
_FRAME_LINE = r"[ \t]++[^\n]*" + _FRAME_END + r"\n"

# Negative lookahead used at the start of a description-line capture.
# Without it, the engine can backtrack the greedy frame-skip and capture
# a frame line as the description (e.g. on strlen-style output, the
# engine would skip 1 frame and capture "c:@F@strlen at file ..." rather
# than skipping both frames and capturing "dereference failure: array
# bounds violated"). The lookahead forbids a frame ending in the current
# line, so the description capture can only succeed on a real
# description line.
_NOT_FRAME = r"(?![^\n]*" + _FRAME_END + r")"

# The "Violated property:" block prefix, shared by error_type / message
# fallbacks and the dedicated error_location spec. Captures the
# "Violated property:" header and its indented file/line description line
# (the part that's always present, regardless of show-stacktrace).
_VIOLATED_PROP_HEADER = (
    r"Violated property:\n[ \t]+file\s+\S+\s+line\s+\d+[^\n]*"
)

# Prefix that skips frame lines and lands on the Nth description line.
# N=1 (first description line) is the error_type target;
# N=2 (skip one description line, capture the next) is the message target.
# ``[ \t]+`` between lines (rather than ``\s+``) prevents skipping blank
# lines — ``\s`` would jump past a blank line to an unrelated line like
# ``VERIFICATION FAILED`` and capture it as the message.
def _description_pattern(*, after_stack_trace: bool, line_offset: int) -> str:
    """Build a regex that lands on a specific description line.

    ``after_stack_trace=True`` skips frames under ``Stack trace:`` (the
    --show-stacktrace shape); ``False`` anchors on ``Violated property:``
    (the no-show-stacktrace shape). ``line_offset`` is 1 for the first
    description line (the error category), 2 for the second (the
    condition / message under a multi-line category).
    """
    if after_stack_trace:
        prefix = r"Stack trace:\n(?:" + _FRAME_LINE + r")*"
    else:
        prefix = _VIOLATED_PROP_HEADER + r"\n"
    # Skip (line_offset - 1) description lines, then capture the next.
    skip = (r"[ \t]+" + _NOT_FRAME + r"[^\n]+\n") * (line_offset - 1)
    return prefix + skip + r"[ \t]+" + _NOT_FRAME + r"([^\n]+?)[ \t]*$"


_UNWIND_LINE = r"[ \t]+(unwinding assertion loop \d+)[ \t]*$"
_as_unwind = format_match(lambda _: "unwind")

# The `** Results:` table, up to its `** N of M properties ...` summary: rows
# under a "<file>[, function <name>]" header, each
# "  UNKNOWN      [main.assertion.2]  line 7  <description>[ (<note>)]".
# The note is not split off: a description may itself end in parentheses.
_CLAIMS = ClaimRegexSpec(
    block=r"^\*\* Results:\n.*?(?=^\*\* |\Z)",
    group=(
        r"^(?P<file>[^ \t\n][^\n]*?)(?:, function (?P<function>[^\n]+))?\n"
        r"(?:[ \t][^\n]*(?:\n|\Z))+"
    ),
    entry=(
        r"^[ \t]+(?P<status>[A-Z]+(?: [A-Z]+)*)[ \t]+\[(?P<property_id>[^\]\n]+)\]"
        r"[ \t]+line[ \t]+(?P<line>\d+)[ \t]+(?P<description>[^\n]*\S)[ \t]*$"
    ),
    statuses={
        "PASSED": "passed",
        "FAILED": "failed",
        "UNKNOWN": "unknown",
        "NOT CHECKED": "not_checked",
    },
)


esbmc_spec: IssueRegexSpec = IssueRegexSpec(
    # Detect ESBMC by its version banner (e.g. "ESBMC version 8.1.0 64-bit x86_64 linux").
    detect=r"^ESBMC version (?P<version>\d+(?:\.\d+)*)",
    versions=[VersionRange(Version.parse("8.7"))],
    success=r"^VERIFICATION SUCCESSFUL$",
    claims=_CLAIMS,
    # Each [Counterexample] section is an issue block.
    # Matches from [Counterexample] to the next one or end of string.
    block=r"\[Counterexample\].*?(?=\[Counterexample\]|\Z)",
    # ESBMC prints the error description in two different places depending
    # on --show-stacktrace. Primary captures from the Stack trace section
    # (the production hot path — contractor always passes the flag); the
    # fallback captures the same data inline under "Violated property:"
    # when the flag isn't set. error_type = first description line,
    # message = second (empty when the category has no follow-on line).
    error_type=try_patterns(
        _description_pattern(after_stack_trace=True, line_offset=1),
        _description_pattern(after_stack_trace=False, line_offset=1),
    ),
    message=try_patterns(
        _description_pattern(after_stack_trace=True, line_offset=2),
        _description_pattern(after_stack_trace=False, line_offset=2),
    ),
    # ESBMC's counterexample names no property id, and its `** Results:` table
    # tags unwinding claims `<fn>.assertion.<n>`. The one class read here is the
    # unwinding claim, from the description ESBMC generates for it, spelled with
    # CBMC's `unwind` class so one check covers both.
    claim_kind=try_patterns(
        _as_unwind(r"Stack trace:\n(?:" + _FRAME_LINE + r")*" + _UNWIND_LINE),
        _as_unwind(_VIOLATED_PROP_HEADER + r"\n" + _UNWIND_LINE),
    ),
    # ESBMC issues are always errors.
    severity=r"(Violated property)",
    stack_trace_spec=StackTraceRegexSpec(
        # Stack trace section: "Stack trace:" followed by indented lines.
        block=missing_hint("Needs --show-stacktrace")(
            r"Stack trace:\n(?:\s+[^\n]+\n)*"
        ),
        # Frame lines, located or not, including any c:@ prefix. ESBMC prints
        # frames deepest-first; deepest_first() reverses the captured list so
        # stack_trace[-1] is the failure frame.
        trace_entry=deepest_first()(r"^[ \t]++[^\n]*" + _FRAME_END),
        trace_index=r"^",
        path=r"file\s+(\S+)",
        # The frame label is the function's name ("main", "operator long").
        # ESBMC prints the symbol id instead when it has no symbol for the
        # frame; an id ("c:@F@main") is not a name, so it yields None.
        name=r"^[ \t]++(?!c:)(.+?)" + _FRAME_END,
        line_index=r"line\s+(\d+)",
    ),
    # The "Violated property:" header carries the canonical violation site.
    # Under contract instrumentation (--enforce-contract), the visible stack
    # frames collapse to the contract-attribute line; the deref location
    # only appears here. Issue.file_path / line_index prefer this when set.
    error_location=ErrorLocationRegexSpec(
        block=_VIOLATED_PROP_HEADER,
        path=r"file\s+(\S+)",
        line_index=r"line\s+(\d+)",
        column_index=r"column\s+(\d+)",
        # The location ends in "function <name>" when it is inside a function;
        # the name is printed the same way by every version.
        function_name=r"\bline\s+\d+(?:\s+column\s+\d+)?\s+function\s+(.+?)[ \t]*$",
    ),
    counterexample_spec=CounterexampleRegexSpec(
        # Counterexample block: from [Counterexample] to Violated property.
        block=r"\[Counterexample\]\n(.*?)(?=Violated property:|\Z)",
        # Each state entry: header + separator + assignment (stops at next state or section).
        trace_entry=r"State\s+\d+\s+file\s+\S+\s+line\s+\d+[^\n]*thread\s+\d+\n[-]+\n.*?(?=\nState\s|\nViolated|\n\n|\Z)",
        trace_index=r"State\s+(\d+)",
        path=r"file\s+(\S+)",
        # Names may contain spaces ("operator long").
        name=r"function\s+(.+?)\s+thread\s+\d+",
        line_index=r"line\s+(\d+)",
        # Require at least one char so states with no assignment return None.
        assignment=r"\n[-]+\n(.+)",
    ),
)

# Up to 8.6 a frame's label is a clang USR; its name is the identifier after the
# last "@F@" ("c:@N@ns@S@Box@F@get#1" -> get). Operators, templates and
# signatures naming a type ("@", also how a lambda nests in its function) give None.
esbmc_pre_8_7_spec: IssueRegexSpec = replace(
    esbmc_spec,
    versions=[VersionRange(upper=Version.parse("8.6"))],
    stack_trace_spec=replace(
        esbmc_spec.stack_trace_spec,
        name=r"^[ \t]+c:\S*@F@(\w+)(?:#[^\s@]*)?" + _FRAME_END,
    ),
)
