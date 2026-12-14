# Author: Yiannis Charalambous

"""ESBMC spec selection by version, and the frame-label fallback no real log
shows. Parsing of real logs per version is in the regression samples."""

from pathlib import Path

import pytest

from formal_lib import IssueSpecOutputParser
from formal_lib.specs import detect_spec, resolve_spec
from formal_lib.specs.esbmc import esbmc_pre_8_7_spec, esbmc_spec


@pytest.mark.parametrize(
    "banner, expected",
    [
        ("ESBMC version 8.6.0 64-bit x86_64 linux", esbmc_pre_8_7_spec),
        ("ESBMC version 8.7.0 64-bit x86_64 linux", esbmc_spec),
        ("ESBMC version 10.0.0 64-bit x86_64 linux", esbmc_spec),
        # Between the ranges (no 8.6.x was released): still ESBMC, newest spec.
        ("ESBMC version 8.6.1 64-bit x86_64 linux", esbmc_spec),
    ],
)
def test_banner_version_selects_spec(banner: str, expected: object) -> None:
    output = f"VERIFICATION SUCCESSFUL\n{banner}\n"
    assert resolve_spec("esbmc", output) is expected
    assert detect_spec(output) is expected


def test_no_banner_falls_back_to_newest_spec() -> None:
    """ESBMC prints its banner only when it loads a config file."""
    assert resolve_spec("esbmc", "VERIFICATION SUCCESSFUL\n") is esbmc_spec


def test_symbol_id_label_has_no_name() -> None:
    """From 8.7 ESBMC prints a frame's symbol id when it has no symbol for it;
    an id is not a name."""
    log = """[Counterexample]

Violated property:
  file t.c line 2 column 3 function f
Stack trace:
  c:@F@f at file t.c line 1 column 1
  assertion
"""
    issue = IssueSpecOutputParser(esbmc_spec).parse_output(log).issues[0]
    assert [frame.name for frame in issue.stack_trace] == [None]



def test_deep_stack_trace_parses() -> None:
    """Frame skipping must stay linear: an ambiguous frame pattern backtracks
    2^frames on every issue whose description has one line."""
    frames = "".join(
        f"  f{i} at file t.c line {i + 1} column 1 function f{i + 1}\n" for i in range(60)
    )
    log = f"[Counterexample]\n\nViolated property:\n  file t.c line 1 column 1\nStack trace:\n{frames}  assertion x\n"
    issue = IssueSpecOutputParser(esbmc_spec).parse_output(log).issues[0]
    assert (issue.error_type, len(issue.stack_trace)) == ("assertion x", 60)


def test_deep_stack_of_empty_location_frames_parses() -> None:
    """The same linearity for frames ESBMC prints with an empty location."""
    frames = "".join(f"  f{i} at \n" for i in range(60))
    log = f"[Counterexample]\n\nViolated property:\n  file t.c line 1 column 1\nStack trace:\n{frames}  assertion x\n"
    issue = IssueSpecOutputParser(esbmc_spec).parse_output(log).issues[0]
    assert (issue.error_type, len(issue.stack_trace)) == ("assertion x", 60)


def test_description_ending_in_at_is_not_a_frame() -> None:
    """ESBMC prints a frame's location after " at ", so a description that
    merely ends in "at" stays the description."""
    log = """[Counterexample]

Violated property:
  file t.c line 2 column 3 function f
Stack trace:
  f at file t.c line 1 column 1
  value looked at
  0
"""
    issue = IssueSpecOutputParser(esbmc_spec).parse_output(log).issues[0]
    assert (issue.error_type, issue.message) == ("value looked at", "0")
    assert [frame.name for frame in issue.stack_trace] == ["f"]


def test_frame_located_without_a_file_has_no_location() -> None:
    """A location of only some of ESBMC's parts is no file and line, so the
    frame is kept without one rather than dropped."""
    log = """[Counterexample]

Violated property:
  file t.c line 2 column 3 function f
Stack trace:
  f at line 2 function f
  main at file t.c line 9 column 1
  assertion
"""
    issue = IssueSpecOutputParser(esbmc_spec).parse_output(log).issues[0]
    assert issue.error_type == "assertion"
    assert [(t.name, t.path) for t in issue.stack_trace] == [("main", Path("t.c")), ("f", None)]
