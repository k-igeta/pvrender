"""
Tests for pvrender.py: unit tests with plain Python, integration tests with pvbatch (skipped
if it is not on PATH). Integration tests write to test/output/<test name>/ (gitignored).

    pytest test/test_pvrender.py                       # all
    pytest test/test_pvrender.py -m "not integration"  # unit tests
    pytest test/test_pvrender.py -m integration        # integration tests
"""

import argparse
import itertools
import json
import math
import os
import re
import shlex
import shutil
import struct
import subprocess
import sys
import xml.etree.ElementTree as ET
import pytest
from os.path import abspath
from types import SimpleNamespace

# ----------------------------------------------------------------
# Paths
# ----------------------------------------------------------------

HERE   = os.path.dirname(os.path.abspath(__file__))
ROOT   = os.path.dirname(HERE)
SCRIPT = os.path.join(ROOT, "pvrender.py")
STATE  = os.path.join(HERE, "radial_wave_state.pvsm")
DATA   = os.path.join(HERE, "data")
OUTDIR = os.path.join(HERE, "output")

# Width used for --size and --image-resolution in integration tests.
# Smaller values run faster; larger values produce more realistic output.
TEST_WIDTH = 1280

INSPECT = os.path.join(HERE, "pv_inspect.py")
MAKE_FIXTURES = os.path.join(HERE, "make_fixtures.py")

if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import pvrender
from pvrender import estimate_mp4_bitrate, parse_filenames, apply_sym, fit_to_box, _PALETTE_ALIASES


# ----------------------------------------------------------------
# Integration test helpers
# ----------------------------------------------------------------

def _pvbatch_version():
    """The (major, minor) version of pvbatch, or None if it is not available."""
    try:
        r = subprocess.run(["pvbatch", "--version"], capture_output=True, text=True, timeout=600)
    except FileNotFoundError:
        return None
    version = re.search(r"paraview version (\d+)\.(\d+)", r.stdout + r.stderr)
    return tuple(map(int, version.groups())) if version else None


PVBATCH_VERSION = _pvbatch_version()


def _run(*extra_args, outname):
    """Run pvrender.py via pvbatch and return CompletedProcess."""
    cmd = [
        "pvbatch", SCRIPT, STATE,
        "-d", DATA,
        "-o", outname,
    ] + list(extra_args)
    return subprocess.run(cmd, capture_output=True, text=True, cwd=ROOT, timeout=600)


def _inspect(*extra_args, outname, state=STATE, datadir=DATA):
    """Run pvrender via test/pv_inspect.py under pvbatch.

    Returns (CompletedProcess, report dict or None). The report is parsed only
    when the return code is 0.
    """
    report = outname + "_report.json"
    if os.path.exists(report):
        os.remove(report)
    cmd = ["pvbatch", INSPECT, report, state]
    if datadir is not None:
        cmd += ["-d", datadir]
    cmd += ["-o", outname] + list(extra_args)
    r = subprocess.run(cmd, capture_output=True, text=True, cwd=ROOT, timeout=600)
    rep = None
    if r.returncode == 0:
        with open(report, encoding="utf-8") as f:
            rep = json.load(f)
    return r, rep


def png_size(path):
    """Return (width, height) of a PNG from its IHDR chunk."""
    with open(path, "rb") as f:
        head = f.read(24)
    return struct.unpack(">II", head[16:24])


@pytest.fixture()
def outdir(request):
    """Create and return a per-test output directory under test/output/."""
    d = os.path.join(OUTDIR, request.node.name)
    os.makedirs(d, exist_ok=True)
    return d


@pytest.fixture(scope="session")
def fixtures():
    """Generate the test fixtures once per session (test/make_fixtures.py under pvbatch).

    Returns the fixture directory. It is deleted and recreated every session.
    """
    d = os.path.join(OUTDIR, "fixtures")
    r = subprocess.run(["pvbatch", MAKE_FIXTURES, d],
                       capture_output=True, text=True, cwd=ROOT, timeout=600)
    assert r.returncode == 0, r.stdout + r.stderr
    for name in ("interp_state.pvsm", "interp_state_unsuppressed.pvsm", "static_state.pvsm",
                 "scaled_rep_state.pvsm", "view_2d_state.pvsm", "sequence_state.pvsm", "right_axis_state.pvsm",
                 "stats_chart_state.pvsm",
                 "blocks_chart_state.pvsm",
                 "component_state.pvsm", "scalar_component_state.pvsm",
                 "missing_component_state.pvsm", "missing_component_direct_state.pvsm",
                 "magnitude_state.pvsm", "same_name_state.pvsm",
                 "shared_colorbar_state.pvsm", "programmable_state.pvsm",
                 "radial_wave_state.py", "blocks_chart_state.py", "programmable_state.py",
                 "image_extractor_state.pvsm",
                 os.path.join("data_big", "radial_wave.pvd"),
                 os.path.join("data_small", "radial_wave.pvd")):
        assert os.path.isfile(os.path.join(d, name)), r.stdout + r.stderr
    return d


# ----------------------------------------------------------------
# Unit tests — import, estimate_mp4_bitrate
# ----------------------------------------------------------------

def test_pvrender_imports_without_paraview():
    assert pvrender.paraview is None


def test_script_with_bom_starts(tmp_path):
    # Some Windows editors save UTF-8 with a byte order mark
    script = tmp_path / "pvrender.py"
    with open(SCRIPT, "rb") as f:
        script.write_bytes(b"\xef\xbb\xbf" + f.read())
    r = subprocess.run([sys.executable, str(script), "--help"],
                       capture_output=True, text=True, timeout=600)
    assert r.returncode == 0, r.stderr
    assert "USAGE" in r.stdout


class TestManual:
    """The module docstring is the manual that --help prints."""

    MANUAL = pvrender.__doc__
    OPTIONS = {o for action in pvrender.build_parser()._actions for o in action.option_strings}

    def test_help_prints_manual(self):
        r = subprocess.run([sys.executable, SCRIPT, "--help"],
                           capture_output=True, text=True, timeout=600)
        assert r.returncode == 0, r.stderr
        assert r.stdout.strip() == self.MANUAL.strip()

    def test_lists_exactly_the_options(self):
        section = self.MANUAL.split("\nOPTIONS\n")[1].split("\nNOTES\n")[0]
        entries = [line for line in section.splitlines() if re.match(r"    -", line)]
        listed = {o for line in entries for o in re.findall(r"(?<!\S)--?[a-z][a-z-]*", line[:31])}
        assert listed == self.OPTIONS - {"-h", "--help"}

    @pytest.mark.parametrize("name", ["manual", "README.md"])
    def test_names_exactly_the_options(self, name):
        text = self.MANUAL
        if name != "manual":
            with open(os.path.join(ROOT, name), encoding="utf-8") as f:
                text = f.read()
        named = set(re.findall(r"(?<![\w-])--[a-z][a-z-]*[a-z]", text))
        assert named - self.OPTIONS <= {"--force-offscreen-rendering", "--cb", "--list", "--frame",
                                        "--cb-data-range", "--plot-data-range", "--version"}
        assert {o for o in self.OPTIONS if o.startswith("--")} - named <= {"--help"}

    def test_defaults(self):
        args = pvrender.parse_args(["x.pvsm"])
        entries = re.findall(r"^    (?:-\w, )?--([a-z-]+)((?:.*\n(?!    -|\n))*.*)", self.MANUAL, re.M)
        defaults = {name: m.group(1) for name, text in entries
                    if (m := re.search(r"\(default:\s+([\w.-]+)", text))}
        assert defaults.pop("time") == "end"
        assert len(defaults) >= 11
        for name, documented in defaults.items():
            value = getattr(args, name.replace("-", "_"))
            value = value[0] if isinstance(value, list) else value
            assert type(value)(documented) == value, name

    def test_examples_parse(self):
        text = self.MANUAL.replace("\\\n", "")
        examples = re.findall(r"^ +(?:pvbatch|pvpython) +pvrender\.py (scene.*)$", text, re.M)
        assert len(examples) > 30
        for example in examples:
            args = pvrender.parse_args(shlex.split(example))
            pvrender.validate_colorbar_args(args, 2)
            pvrender.build_plot_specs(args, 2)


class TestEstimateMp4Bitrate:

    def test_1080p_typical(self):
        # 1920*1080*30*0.1 = 6,220,800 → rounds to 6.2 Mbps
        assert estimate_mp4_bitrate(1920, 1080, 30, 0.1) == 6_200_000

    def test_720p_typical(self):
        # 1280*720*30*0.1 = 2,764,800 → rounds to 2.8 Mbps
        assert estimate_mp4_bitrate(1280, 720, 30, 0.1) == 2_800_000

    def test_minimum_enforced(self):
        assert estimate_mp4_bitrate(10, 10, 1, 0.1) == 200_000

    def test_maximum_enforced(self):
        assert estimate_mp4_bitrate(10000, 10000, 240, 0.2) == 50_000_000

    def test_result_rounded_to_100k(self):
        br = estimate_mp4_bitrate(1920, 1080, 30, 0.1)
        assert br % 100_000 == 0

    def test_higher_motion_factor_gives_higher_bitrate(self):
        low  = estimate_mp4_bitrate(1920, 1080, 30, 0.05)
        high = estimate_mp4_bitrate(1920, 1080, 30, 0.20)
        assert high > low

    def test_higher_framerate_gives_higher_bitrate(self):
        slow = estimate_mp4_bitrate(1920, 1080, 24)
        fast = estimate_mp4_bitrate(1920, 1080, 60)
        assert fast > slow

    @pytest.mark.parametrize("bad_args", [
        (0, 1080, 30),
        (1920, 0, 30),
        (1920, 1080, 0),
    ])
    def test_non_positive_dimension_raises(self, bad_args):
        with pytest.raises(ValueError):
            estimate_mp4_bitrate(*bad_args)

    def test_zero_motion_factor_raises(self):
        with pytest.raises(ValueError):
            estimate_mp4_bitrate(1920, 1080, 30, motion_factor=0)

    def test_negative_motion_factor_raises(self):
        with pytest.raises(ValueError):
            estimate_mp4_bitrate(1920, 1080, 30, motion_factor=-0.1)


# ----------------------------------------------------------------
# Unit tests — fit_to_box, parse_filenames
# ----------------------------------------------------------------

class TestFitToBox:

    @pytest.mark.parametrize("w, h, n, expected", [
        (2145, 777, 1920, (1920, 695)),
        (600, 900, 1920, (1280, 1920)),
        (100, 50, 1920, (1920, 960)),
        (1000, 1000, 500, (500, 500)),
    ])
    def test_fit_to_box(self, w, h, n, expected):
        assert fit_to_box(w, h, n) == expected

    def test_fit_to_box_minimum_one(self):
        assert fit_to_box(10000, 1, 100) == (100, 1)


class TestParseFilenames:

    def test_single_entry(self):
        result = parse_filenames("{'reader.pvd': '/some/path.pvd'}")
        assert len(result) == 1
        assert result[0]["name"] == "reader.pvd"
        assert result[0]["FileName"] == abspath("/some/path.pvd")

    def test_multiple_entries(self):
        result = parse_filenames("{'a.pvd': '/a.pvd', 'b.vtp': '/b.vtp'}")
        assert len(result) == 2
        assert {r["name"] for r in result} == {"a.pvd", "b.vtp"}

    def test_relative_path_becomes_absolute(self):
        result = parse_filenames("{'r.pvd': 'relative/path.pvd'}")
        assert os.path.isabs(result[0]["FileName"])

    def test_invalid_syntax_raises(self):
        with pytest.raises(ValueError, match="Failed to parse"):
            parse_filenames("{not valid python}")

    def test_not_a_dict_raises(self):
        with pytest.raises(ValueError, match="must be a dictionary"):
            parse_filenames("['a', 'b']")

    def test_empty_dict(self):
        assert parse_filenames("{}") == []


@pytest.mark.parametrize("flags, message", [
    (["-f", "notadict"], "--filenames"),
    (["-f", "['a']"], "must be a dictionary"),
    (["--size", "0"], "--size must be > 0"),
    (["--framerate", "0"], "--framerate must be > 0"),
    (["--motion-factor", "0"], "--motion-factor must be > 0"),
    (["--cb-range", "x", "0", "1"], "N: invalid int value: 'x'"),
    (["--cb-discretize", "1", "1"], "STEPS must be >= 2"),
    (["--plot-auto", "1", "z"], "AXIS: unknown plot axis 'z'"),
    (["--plot-log", "1", "x", "maybe"], "must be on or off"),
])
def test_parse_errors(capsys, flags, message):
    with pytest.raises(SystemExit):
        pvrender.parse_args(["x.pvsm", *flags])
    err = capsys.readouterr().err
    assert "error: " in err and message in err


# ----------------------------------------------------------------
# Unit tests — ranges
# ----------------------------------------------------------------

def test_range_union():
    union = pvrender.range_union
    assert union(None, None) is None
    assert union(None, [1, 2]) == (1, 2) == union((1, 2), None)
    assert union((0, 2), (1, 5)) == (0, 5)
    assert union((0, 2), (1e299, -1e299)) == (0, 2)     # VTK's range of an empty array
    assert union(None, (math.nan, math.nan)) is None
    assert pvrender.union_of([None, (1, 2), (-1, 0)]) == (-1, 2)
    assert pvrender.union_of([]) is None


def test_range_times():
    times = pvrender.range_times
    for mode in ("all", "grow", "clamp"):
        assert times([1, 2, 3], None, mode) == [1, 2, 3]
    assert times([1, 2, 3], 2.5, "all") == [1, 2, 3, 2.5]
    assert times([1, 2, 3], 2.5, "grow") == [1, 2, 2.5]
    assert times([1, 2, 3], 2.5, "clamp") == [2.5]


def test_collect_entries(capsys):
    ranges = {0: (1, 2), 1: None, 2: (3, 4)}
    assert pvrender.collect_entries(ranges.get, [0, 1, 2], "X") == [[0, 1, 2], [2, 3, 4]]
    assert "X: no data range found in 1 frame(s)" in capsys.readouterr().err
    assert pvrender.collect_entries(ranges.get, [1], "X") == []
    assert "range left as in state" in capsys.readouterr().err


def test_apply_ranges_nearest_entry():
    applied = []
    pvrender.apply_ranges([(lambda *r: applied.append(r), [[0, 1, 2], [1, 3, 4]])], 0.6)
    assert applied == [(3, 4)]


# ----------------------------------------------------------------
# Unit tests — palette alias resolution
# ----------------------------------------------------------------

class TestPaletteAliases:

    @pytest.mark.parametrize("alias, expected", list(_PALETTE_ALIASES.items()))
    def test_alias_resolves(self, alias, expected):
        assert _PALETTE_ALIASES.get(alias, alias) == expected

    @pytest.mark.parametrize("full_name", [
        "WarmGrayBackground",
        "DarkGrayBackground",
        "NeutralGrayBackground",
        "LightGrayBackground",
        "WhiteBackground",
        "BlackBackground",
        "GradientBackground",
    ])
    def test_full_name_passes_through(self, full_name):
        assert _PALETTE_ALIASES.get(full_name, full_name) == full_name

    def test_gray_and_grey_map_to_same(self):
        assert _PALETTE_ALIASES["gray"] == _PALETTE_ALIASES["grey"]


# ----------------------------------------------------------------
# Unit tests — argument robustness helpers
# ----------------------------------------------------------------

@pytest.mark.parametrize("name,expected", [
    ("results/run_1.5", "results/run_1.5"), ("out.png", "out"), ("out.MP4", "out"),
    ("a.b/c", "a.b/c"), ("x.pvsm", "x")])
def test_strip_output_extension(name, expected):
    assert pvrender.strip_output_extension(name) == expected


def test_resolve_layout_index():
    names = ["Layout #1", "Layout #2"]
    assert pvrender.resolve_layout_index("1", names) == 0
    assert pvrender.resolve_layout_index("2", names) == 1
    assert pvrender.resolve_layout_index("Layout #2", names) == 1
    for bad in ("0", "-1", "3", "nope"):
        with pytest.raises(SystemExit):
            pvrender.resolve_layout_index(bad, names)


def test_resolve_frame_window():
    assert pvrender.resolve_frame_window(0, -1, 1, 21) == (0, 20)
    assert pvrender.resolve_frame_window(0, -1, 1, 1) == (0, 0)
    for bad in [(50, -1, 1, 21), (5, 3, 1, 21), (0, -1, 0, 21), (0, 5, 0, 21), (0, 21, 1, 21)]:
        with pytest.raises(SystemExit):
            pvrender.resolve_frame_window(*bad)


def test_sequence_frame_times():
    # ParaView 6.1 'Sequence' mode: NumberOfFrames evenly spaced over StartTime..EndTime
    assert pvrender.sequence_frame_times(0.0, 1.0, 10) == pytest.approx(
        [i / 9 for i in range(10)])
    assert pvrender.sequence_frame_times(0.0, 10.0, 41)[20] == pytest.approx(5.0)
    assert pvrender.sequence_frame_times(2.5, 3.5, 1) == [2.5]


def test_version_warning():
    assert isinstance(pvrender.paraview_version_warning((5, 13)), str)
    assert pvrender.paraview_version_warning((6, 0)) is None
    assert pvrender.paraview_version_warning((7, 0)) is None


@pytest.mark.parametrize("cb_range", [
    ['x', '1', '5'], ['1', 'abc', '5'], ['1', '5', '1'], ['1', '1', '1'], ['1', 'nan', '1']])
def test_cb_range_non_numeric_and_order(cb_range):
    with pytest.raises(SystemExit):
        pvrender.parse_args(["x.pvsm", "--cb-range", *cb_range])


def test_validate_cb_range_ok():
    args = pvrender.parse_args(["x.pvsm", "--cb-range", "1", "0", "5"])
    pvrender.validate_colorbar_args(args, 2)


# ----------------------------------------------------------------
# --cb-share: one common range for several colorbars
# ----------------------------------------------------------------

class _FakeLut:
    """The part of a lookup table proxy that the static colorbar limits use. floor and ceil
    clip the range, as ParaView does with the lower bound of a log-scale color map."""

    def __init__(self, floor=-math.inf, ceil=math.inf):
        self.floor, self.ceil = floor, ceil
        self.RescaleTransferFunction(0.0, 1.0)

    def RescaleTransferFunction(self, lo, hi):
        self.RGBPoints = [max(lo, self.floor), 0, 0, 0, min(hi, self.ceil), 1, 1, 1]

    @property
    def range(self):
        return (self.RGBPoints[0], self.RGBPoints[-4])


def _apply_limits(monkeypatch, data, *flags, luts=None):
    """Run apply_static_colorbar_ranges on fake colorbars; data[i] is the data range of
    colorbar i + 1 (None: not found). Returns the resulting range of each colorbar."""
    luts = luts or [_FakeLut() for _ in data]
    colorbars = {n: pvrender.Colorbar(lut, f"a{n}", "POINTS", r)
                 for n, (lut, r) in enumerate(zip(luts, data), 1)}
    monkeypatch.setattr(pvrender, "colorbar_range", lambda cb: cb.sources)
    args = pvrender.parse_args(["x.pvsm", *flags])
    pvrender.validate_colorbar_args(args, len(colorbars))
    pvrender.apply_static_colorbar_ranges(args, colorbars)
    return [lut.range for lut in luts]


_EXAMPLE = [(-10.0, 10.0), (-25.0, 35.0)]


def test_cb_share_parsed_as_groups():
    args = pvrender.parse_args(["x.pvsm", "--cb-share", "1", "2", "--cb-share", "3", "4", "5"])
    assert args.cb_share == [[1, 2], [3, 4, 5]]
    assert pvrender.parse_args(["x.pvsm"]).cb_share == []


def test_cb_share_issue_example(monkeypatch, capsys):
    flags = ["--cb-data-range-all", "1", "2", "--cb-sym", "1", "2"]
    assert _apply_limits(monkeypatch, _EXAMPLE, *flags) == [(-10, 10), (-35, 35)]
    assert _apply_limits(monkeypatch, _EXAMPLE, *flags, "--cb-share", "1", "2") == [
        (-35, 35), (-35, 35)]
    assert capsys.readouterr().err == ""


def test_cb_share_groups_are_independent(monkeypatch, capsys):
    data = [(0.0, 1.0), (2.0, 3.0), (-5.0, 0.0), (-1.0, 7.0), (4.0, 9.0)]
    assert _apply_limits(monkeypatch, data, "--cb-data-range-all", "1", "2", "3", "4", "5",
                         "--cb-share", "1", "2", "--cb-share", "4", "3") == [
        (0, 3), (0, 3), (-5, 7), (-5, 7), (4, 9)]
    assert capsys.readouterr().err == ""


def test_cb_share_member_without_data_takes_group_range_and_warns(monkeypatch, capsys):
    assert _apply_limits(monkeypatch, [(-2.0, 3.0), None], "--cb-data-range-all", "1", "2",
                         "--cb-share", "1", "2") == [(-2, 3), (-2, 3)]
    err = capsys.readouterr().err
    assert "colorbar 2: no data range found for 'a2'" in err and "--cb-share" in err


def test_cb_share_group_without_any_data_is_left(monkeypatch, capsys):
    assert _apply_limits(monkeypatch, [None, None], "--cb-data-range-all", "1", "2",
                         "--cb-share", "1", "2") == [(0, 1), (0, 1)]
    assert capsys.readouterr().err.count("range left as in state") == 2


@pytest.mark.parametrize("flags", [
    ["--cb-data-range-all", "1", "2", "3"],
    ["--cb-data-range-all", "2", "3", "1"],
    ["--cb-data-range-all", "1", "3", "--cb-range", "2", "10", "11"],
])
def test_cb_share_wins_over_colorbar_with_same_color_map(monkeypatch, capsys, flags):
    # colorbars 1 and 2 use one lookup table; only 1 is in the group with 3
    one, other = _FakeLut(), _FakeLut()
    assert _apply_limits(monkeypatch, [(-1.0, 1.0), (10.0, 11.0), (0.0, 4.0)],
                         *flags, "--cb-share", "1", "3",
                         luts=[one, one, other]) == [(-1, 4), (-1, 4), (-1, 4)]
    assert ("warning: --cb-share 1 3: colorbar 2 uses a color map of the group, but its range "
            "would be [10, 11] instead of [-1, 4]") in capsys.readouterr().err


@pytest.mark.parametrize("flags, expected, ignored, used", [
    (["--cb-data-range-all", "1", "2"], (10, 11), 1, 2),
    (["--cb-data-range-all", "2", "1"], (-1, 1), 2, 1),
    (["--cb-range", "2", "3", "4", "--cb-data-range-all", "1"], (-1, 1), 2, 1),
    (["--cb-data-range-all", "2", "--cb-data-range-clamp", "1"], (10, 11), 2, 1),
])
def test_static_ranges_on_one_color_map_warn(monkeypatch, capsys, flags, expected, ignored, used):
    one, other = _FakeLut(), _FakeLut()
    data = [(-1.0, 1.0), (10.0, 11.0), (0.0, 4.0)]
    assert _apply_limits(monkeypatch, data, *flags, luts=[one, one, other])[0] == expected
    assert capsys.readouterr().err == (
        f"warning: colorbar {ignored} uses the color map of colorbar {used}, which has only one "
        f"range; the range of colorbar {ignored} is ignored\n")
    # no conflict: color maps of their own, or equal ranges
    _apply_limits(monkeypatch, data, *flags)
    _apply_limits(monkeypatch, [(-1.0, 1.0)] * 2, "--cb-data-range-all", "1", "2",
                  luts=[one, one])
    assert capsys.readouterr().err == ""


def test_cb_share_same_color_map_and_range_is_no_conflict(monkeypatch, capsys):
    one, other = _FakeLut(), _FakeLut()
    _apply_limits(monkeypatch, [(-1.0, 1.0), (-1.0, 4.0), (0.0, 4.0)],
                  "--cb-data-range-all", "1", "2", "3", "--cb-share", "1", "3",
                  luts=[one, one, other])
    assert capsys.readouterr().err == ""


@pytest.mark.parametrize("n_same", [1, 2])
def test_cb_share_groups_with_same_color_maps_warn(monkeypatch, capsys, n_same):
    # with two color maps in common, the groups end up with equal ranges, but one group
    # does not have the range of its own data
    a, b = _FakeLut(), _FakeLut()
    luts = [a, b, a, b if n_same == 2 else _FakeLut()]
    _apply_limits(monkeypatch, [*_EXAMPLE, (0.0, 2.0), (0.0, 1.0)],
                  "--cb-data-range-all", "1", "2", "3", "4",
                  "--cb-share", "1", "2", "--cb-share", "3", "4", luts=luts)
    err = capsys.readouterr().err
    assert "--cb-share 1 2: colorbar 3 uses a color map of the group" in err
    assert "--cb-share 3 4: colorbar 1 uses a color map of the group" in err


@pytest.mark.parametrize("clip", [{"floor": 0.1}, {"ceil": 30.0}])
def test_cb_share_warns_when_range_is_not_common(monkeypatch, capsys, clip):
    # e.g. a log-scale color map and data below zero
    _apply_limits(monkeypatch, _EXAMPLE, "--cb-data-range-all", "1", "2",
                  "--cb-share", "1", "2", luts=[_FakeLut(), _FakeLut(**clip)])
    assert "warning: --cb-share 1 2: the colorbars did not get one common range" in (
        capsys.readouterr().err)


def test_cb_share_color_map_without_points(monkeypatch):
    # a categorical color map can have no RGBPoints, so it has no range to compare
    class NoPoints(_FakeLut):
        def RescaleTransferFunction(self, lo, hi):
            self.RGBPoints = []
        range = None
    assert _apply_limits(monkeypatch, _EXAMPLE, "--cb-data-range-all", "1", "2",
                         "--cb-share", "1", "2", luts=[NoPoints(), _FakeLut()]) == [
        None, (-25, 35)]


@pytest.mark.parametrize("mode", ["--cb-data-range-clamp", "--cb-data-range-grow"])
def test_cb_share_warns_when_per_frame_range_uses_color_map(monkeypatch, capsys, mode):
    # colorbar 3 uses the lookup table of colorbar 1, and its per-frame ranges come later
    one, two = _FakeLut(), _FakeLut()
    flags = ["--cb-data-range-all", "1", "2", "--cb-share", "1", "2", mode, "3"]
    data = [*_EXAMPLE, (0.0, 1.0)]
    _apply_limits(monkeypatch, data, *flags, luts=[one, two, one])
    err = capsys.readouterr().err
    assert "--cb-share 1 2: colorbar 3 uses a color map of the group" in err
    _apply_limits(monkeypatch, data, *flags)
    assert capsys.readouterr().err == ""
    # no data in the group: there is no common range to replace
    _apply_limits(monkeypatch, [None, None, (0.0, 1.0)], *flags, luts=[one, two, one])
    assert "--cb-share" not in capsys.readouterr().err


@pytest.mark.parametrize("flags", [
    ["--cb-data-range-all", "1", "2", "--cb-share", "1", "2"],
    ["--cb-data-range-all", "1", "2", "--cb-share", "2", "1", "2"],
    ["--cb-data-range-all", "1", "2", "3", "4", "--cb-share", "1", "2", "--cb-share", "3", "4"],
    # --cb-sym for a whole group, and for a colorbar outside the groups
    ["--cb-data-range-all", "1", "2", "3", "4", "--cb-share", "1", "2", "--cb-share", "3", "4",
     "--cb-sym", "2", "1"],
    ["--cb-data-range-all", "1", "2", "3", "--cb-share", "1", "2", "--cb-sym", "3"],
])
def test_validate_cb_share_ok(flags):
    pvrender.validate_colorbar_args(pvrender.parse_args(["x.pvsm", *flags]), 4)


@pytest.mark.parametrize("flags, message", [
    (["--cb-data-range-all", "1", "--cb-share", "1"], "two different indices"),
    (["--cb-data-range-all", "1", "--cb-share", "1", "1"], "two different indices"),
    (["--cb-data-range-all", "1", "--cb-share", "1", "2"], "--cb-data-range-all"),
    (["--cb-data-range-all", "1", "--cb-range", "2", "0", "1", "--cb-share", "1", "2"],
     "--cb-data-range-all"),
    (["--cb-data-range-all", "1", "--cb-data-range-clamp", "2", "--cb-share", "1", "2"],
     "--cb-data-range-all"),
    (["--cb-data-range-all", "1", "--cb-data-range-grow", "2", "--cb-share", "1", "2"],
     "--cb-data-range-all"),
    (["--cb-data-range-all", "1", "2", "3", "--cb-share", "1", "2", "--cb-share", "2", "3"],
     "two --cb-share groups"),
    (["--cb-data-range-all", "1", "2", "--cb-share", "1", "2", "--cb-share", "1", "2"],
     "two --cb-share groups"),
    (["--cb-data-range-all", "1", "5", "--cb-share", "1", "5"], "out of range"),
    (["--cb-data-range-all", "1", "2", "--cb-share", "1", "2", "--cb-sym", "1"],
     r"--cb-share \[1, 2\]: --cb-sym is missing for \[2\]"),
    (["--cb-data-range-all", "1", "2", "3", "4", "--cb-share", "1", "2",
      "--cb-share", "3", "4", "--cb-sym", "1", "2", "4"],
     r"--cb-share \[3, 4\]: --cb-sym is missing for \[3\]"),
])
def test_validate_cb_share_errors(flags, message):
    with pytest.raises(SystemExit, match=message):
        pvrender.validate_colorbar_args(pvrender.parse_args(["x.pvsm", *flags]), 4)


# ----------------------------------------------------------------
# Unit tests — data-path checks
# ----------------------------------------------------------------

def test_parse_pvd_files():
    files = pvrender.parse_pvd_files(os.path.join(DATA, "radial_wave.pvd"))
    assert len(files) == 21
    assert files[0].endswith("radial_wave_0_0.vtp")
    assert all(os.path.isabs(f) for f in files)
    assert all(os.path.isfile(f) for f in files)


def test_is_inside_dir(tmp_path, monkeypatch):
    inside = pvrender.is_inside_dir
    run = os.path.join(str(tmp_path), "data", "run")
    assert inside(os.path.join(run, "a.vtp"), run)
    assert inside(os.path.join(run, "sub", "a.vtp"), run)
    assert inside(os.path.join(run, "a.vtp"), run + os.sep)          # trailing separator
    assert not inside(os.path.join(str(tmp_path), "data", "run1", "a.vtp"), run)
    assert not inside(os.path.join(str(tmp_path), "shared.csv"), run)

    # relative directory, resolved against the cwd
    monkeypatch.chdir(tmp_path)
    assert inside(os.path.join(str(tmp_path), "rel", "a.vtp"), "rel")
    assert inside(os.path.join(str(tmp_path), "rel", "a.vtp"), "rel" + os.sep)
    assert not inside(os.path.join(str(tmp_path), "other", "a.vtp"), "rel")

    if os.name == "nt":
        assert inside("C:/data/run/a.vtp", r"C:\data\run")             # forward vs back slashes
        assert inside(r"C:\data\run\a.vtp", "C:/data/run/")
        assert inside(r"C:\data\run\sub/a.vtp", "C:/data\\run\\")
        assert inside(r"c:\DATA\Run\a.vtp", r"C:\data\run")            # case differences
        assert inside(r"C:\data\run\a.vtp", r"c:\Data\RUN")
        assert not inside(r"C:\data\run1\a.vtp", r"C:\data\run")       # prefix is not inside
        assert not inside(r"D:\data\run\a.vtp", r"C:\data\run")        # across drives


def test_check_data_paths(tmp_path):
    run = tmp_path / "run"
    run.mkdir()
    (run / "a.vtp").write_text("")
    shared = tmp_path / "shared.csv"
    shared.write_text("")
    pvd = run / "r.pvd"
    pvd.write_text(
        '<VTKFile type="Collection"><Collection>'
        '<DataSet timestep="0" file="a.vtp"/>'
        '<DataSet timestep="1" file="sub/gone.vtp"/>'
        '</Collection></VTKFile>')

    readers = [
        {"name": "missing.vtp",      "paths": [str(run / "nope.vtp")],      "used": True},
        {"name": "r.pvd",            "paths": [str(pvd)],                   "used": True},
        {"name": "ok.vtp",           "paths": [str(run / "a.vtp")],         "used": True},
        {"name": "shared.csv",       "paths": [str(shared)],                "used": True},
        {"name": "kept.csv",         "paths": [str(shared)],                "used": True},
        {"name": "kept_missing.csv", "paths": [str(tmp_path / "gone.csv")], "used": True},
        {"name": "unused.vtp",       "paths": [str(tmp_path / "x.vtp")],    "used": False},
    ]
    keep = {"kept.csv", "kept_missing.csv"}

    missing, outside = pvrender.check_data_paths(readers, str(run), keep)
    assert missing == [
        f"missing.vtp: {run / 'nope.vtp'}",
        f"r.pvd: {run / 'sub' / 'gone.vtp'}",
        f"kept_missing.csv: {tmp_path / 'gone.csv'}",
    ]
    assert outside == [f"shared.csv: {shared}"]

    missing, outside = pvrender.check_data_paths(readers, None, set())
    assert len(missing) == 3
    assert outside == []


# ----------------------------------------------------------------
# Unit tests — camera fit
# ----------------------------------------------------------------

def _sub(a, b):
    return [x - y for x, y in zip(a, b)]


def _dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def _unit(a):
    n = math.sqrt(_dot(a, a))
    return [x / n for x in a]


def _cross(a, b):
    return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]


def _corner_ratios(cam, view_up, view_angle, parallel, aspect, bounds, margin_pct):
    """For each bounds corner: the larger of |x|/half-width and |y|/half-height of the
    margin-shrunk viewport of cam (<= 1 means inside), and its depth in front of the camera."""
    d = _unit(_sub(cam["focal_point"], cam["position"]))
    u = _unit(_sub(view_up, [_dot(view_up, d) * c for c in d]))
    r = _cross(d, u)
    s = 1 - 2 * margin_pct / 100
    tv = math.tan(math.radians(view_angle) / 2)
    out = []
    for c in itertools.product(bounds[0:2], bounds[2:4], bounds[4:6]):
        v = _sub(c, cam["position"])
        x, y, depth = _dot(v, r), _dot(v, u), _dot(v, d)
        if parallel:
            hw, hh = aspect * s * cam["parallel_scale"], s * cam["parallel_scale"]
        else:
            hw, hh = tv * aspect * s * depth, tv * s * depth
        out.append((max(abs(x) / hw, abs(y) / hh), depth))
    return out


class TestFitCamera:

    POS = [3.0, -4.0, 2.0]
    FOCAL = [0.5, 0.25, -0.5]
    UP = [0.1, 0.3, 1.0]       # not orthogonal to the view direction on purpose
    ANGLE = 30.0
    BOUNDS = [-1.0, 1.5, -0.5, 0.75, -0.2, 0.3]
    SMALL = [0.4, 0.6, 0.2, 0.3, -0.5, -0.45]
    BIG = [-5.0, 5.0, -5.0, 5.0, -1.0, 1.0]

    def _fit(self, bounds=None, aspect=1.0, parallel=False, scale=1.0, margin=5.0, mode="fit",
             pos=None, focal=None):
        return pvrender.fit_camera(pos or self.POS, focal or self.FOCAL, self.UP, self.ANGLE,
                                   parallel, scale, aspect,
                                   bounds or self.BOUNDS, margin, mode)

    @staticmethod
    def _dist(cam):
        return math.dist(cam["position"], cam["focal_point"])

    def _same_direction(self, cam):
        d0 = _unit(_sub(self.FOCAL, self.POS))
        d1 = _unit(_sub(cam["focal_point"], cam["position"]))
        return all(abs(a - b) < 1e-12 for a, b in zip(d0, d1))

    @pytest.mark.parametrize("aspect, parallel", [(1.0, False), (2.0, False), (1.5, True)])
    def test_fit_corners_inside_and_tight(self, aspect, parallel):
        cam = self._fit(aspect=aspect, parallel=parallel)
        ratios = _corner_ratios(cam, self.UP, self.ANGLE, parallel, aspect, self.BOUNDS, 5.0)
        assert all(depth > 0 for _, depth in ratios)
        assert all(ratio <= 1 + 1e-9 for ratio, _ in ratios)
        assert abs(max(ratio for ratio, _ in ratios) - 1) < 1e-6      # tight

    @pytest.mark.parametrize("parallel", [False, True])
    def test_fit_keeps_view_direction_and_centers(self, parallel):
        cam = self._fit(parallel=parallel)
        assert self._same_direction(cam)
        b = self.BOUNDS
        center = [(b[0] + b[1]) / 2, (b[2] + b[3]) / 2, (b[4] + b[5]) / 2]
        assert all(abs(a - c) < 1e-12 for a, c in zip(cam["focal_point"], center))

    @pytest.mark.parametrize("parallel, scale", [(False, 1.0), (True, 5.0)])
    def test_out_bounds_inside_returns_input(self, parallel, scale):
        cam = self._fit(bounds=self.SMALL, parallel=parallel, scale=scale, mode="out")
        assert cam == {"position": self.POS, "focal_point": self.FOCAL, "parallel_scale": scale}

    def test_out_large_bounds_moves_back(self):
        cam = self._fit(bounds=self.BIG, mode="out")
        assert self._dist(cam) > math.dist(self.POS, self.FOCAL)
        assert cam["focal_point"] == self.FOCAL
        assert self._same_direction(cam)
        ratios = _corner_ratios(cam, self.UP, self.ANGLE, False, 1.0, self.BIG, 5.0)
        assert all(ratio <= 1 + 1e-9 and depth > 0 for ratio, depth in ratios)

    def test_out_large_bounds_parallel_grows_scale(self):
        cam = self._fit(bounds=self.BIG, parallel=True, scale=1.0, mode="out")
        assert cam["parallel_scale"] > 1.0
        assert cam["focal_point"] == self.FOCAL
        assert self._same_direction(cam)
        ratios = _corner_ratios(cam, self.UP, self.ANGLE, True, 1.0, self.BIG, 5.0)
        assert all(ratio <= 1 + 1e-9 and depth > 0 for ratio, depth in ratios)

    def test_fit_small_bounds_moves_in(self):
        cam = self._fit(bounds=self.SMALL)
        assert self._dist(cam) < math.dist(self.POS, self.FOCAL)

    BOX = [-10.0, 10.0, -10.0, 10.0, -10.0, 10.0]
    BOX_DIAG = math.sqrt(3 * 20.0 ** 2)

    @pytest.mark.parametrize("mode", ["fit", "out"])
    def test_parallel_fit_clears_all_corners(self, mode):
        # The camera is 1 unit from the focal point, but the box reaches 10 units towards it.
        # Every corner must be at least one bounds diagonal in front of the camera, a real
        # clearance against the near clipping plane (not just depth > 0).
        cam = self._fit(bounds=self.BOX, parallel=True, scale=100.0, mode=mode,
                        pos=[0.0, 0.0, 1.0], focal=[0.0, 0.0, 0.0])
        ratios = _corner_ratios(cam, self.UP, self.ANGLE, True, 1.0, self.BOX, 5.0)
        assert all(depth >= self.BOX_DIAG - 1e-9 for _, depth in ratios)

    @pytest.mark.parametrize("z", [15.0, 100.0])
    def test_parallel_out_adequate_clearance_unchanged(self, z):
        # Nearest corner is 10 from the focal point; z = 15 clears it by 5 (>= 5 % of the
        # diagonal, < one diagonal), z = 100 by far. The scale fits: inputs returned exactly.
        pos = [0.0, 0.0, z]
        cam = self._fit(bounds=self.BOX, parallel=True, scale=100.0, mode="out",
                        pos=pos, focal=[0.0, 0.0, 0.0])
        assert cam == {"position": pos, "focal_point": [0.0, 0.0, 0.0], "parallel_scale": 100.0}

    def test_parallel_fit_adequate_clearance_keeps_distance(self):
        cam = self._fit(bounds=self.BOX, parallel=True, pos=[0.0, 0.0, 15.0],
                        focal=[0.0, 0.0, 0.0])
        assert abs(self._dist(cam) - 15.0) < 1e-12

    @pytest.mark.parametrize("parallel", [False, True])
    def test_margin_zero_corner_on_edge(self, parallel):
        cam = self._fit(margin=0.0, parallel=parallel, aspect=1.25)
        ratios = _corner_ratios(cam, self.UP, self.ANGLE, parallel, 1.25, self.BOUNDS, 0.0)
        assert all(ratio <= 1 + 1e-9 for ratio, _ in ratios)
        assert abs(max(ratio for ratio, _ in ratios) - 1) < 1e-9

    def test_larger_margin_moves_back(self):
        assert self._dist(self._fit(margin=20.0)) > self._dist(self._fit(margin=5.0))

    @pytest.mark.parametrize("margin", ["-1", "50", "60"])
    def test_fit_margin_out_of_range_parse_error(self, margin):
        with pytest.raises(SystemExit):
            pvrender.parse_args(["x.pvsm", "--fit-camera", "fit", "--fit-margin", margin])

    def test_fit_args_defaults(self):
        args = pvrender.parse_args(["x.pvsm"])
        assert args.fit_camera is None and args.fit_margin == 5.0
        args = pvrender.parse_args(["x.pvsm", "--fit-camera", "out", "--fit-margin", "0"])
        assert args.fit_camera == "out" and args.fit_margin == 0.0



# ----------------------------------------------------------------
# Integration tests — require pvbatch
# ----------------------------------------------------------------

pytestmark_pvbatch = pytest.mark.skipif(
    PVBATCH_VERSION is None,
    reason="pvbatch not available",
)


@pytestmark_pvbatch
@pytest.mark.integration
class TestIntegration:

    # -- basic actions --

    def test_save_image_png(self, outdir):
        out = os.path.join(outdir, "out")
        r = _run("--si", "--time", "1", "--size", str(TEST_WIDTH), outname=out)
        assert r.returncode == 0, r.stderr
        assert "ompatibility version" not in r.stdout + r.stderr   # a warning of ParaView
        assert os.path.isfile(out + ".png")

    def test_save_image_jpg(self, outdir):
        out = os.path.join(outdir, "out")
        r = _run("--si", "--time", "1", "--size", str(TEST_WIDTH),
                 "--image-format", "jpg", outname=out)
        assert r.returncode == 0, r.stderr
        assert os.path.isfile(out + ".jpg")

    def test_save_animation_mp4(self, outdir):
        out = os.path.join(outdir, "out")
        r = _run("--sa", "--size", str(TEST_WIDTH),
                 "--frame-start", "0", "--frame-end", "2", outname=out)
        assert r.returncode == 0, r.stderr
        assert os.path.isfile(out + ".mp4")

    def test_save_animation_short_mp4(self, outdir):
        out = os.path.join(outdir, "out")
        r = _run("--sa", "--size", str(TEST_WIDTH),
                 "--frame-start", "0", "--frame-end", "5", outname=out)
        assert r.returncode == 0, r.stderr
        assert os.path.isfile(out + ".mp4")

    def test_save_state_pvsm(self, outdir):
        out = os.path.join(outdir, "out")
        r = _run("--ss", "--time", "1", "--size", str(TEST_WIDTH), outname=out)
        assert r.returncode == 0, r.stderr
        assert os.path.isfile(out + ".pvsm")

    def test_save_extracts(self, outdir):
        out = os.path.join(outdir, "out")
        r = _run("--se", "--frame-start", "0", "--frame-end", "2", outname=out)
        assert r.returncode == 0, r.stderr

    def test_save_image_and_animation(self, outdir):
        out = os.path.join(outdir, "out")
        r = _run("--si", "--sa", "--size", str(TEST_WIDTH),
                 "--frame-start", "0", "--frame-end", "2", outname=out)
        assert r.returncode == 0, r.stderr
        assert os.path.isfile(out + ".png")
        assert os.path.isfile(out + ".mp4")

    # -- --size --

    def test_size_single_value(self, outdir):
        out = os.path.join(outdir, "out")
        r = _run("--si", "--time", "1", "--size", "400", outname=out)
        assert r.returncode == 0, r.stderr
        assert os.path.isfile(out + ".png")

    def test_size_two_values(self, outdir):
        out = os.path.join(outdir, "out")
        r = _run("--si", "--time", "1", "--size", str(TEST_WIDTH), "200", outname=out)
        assert r.returncode == 0, r.stderr
        assert os.path.isfile(out + ".png")

    def test_size_three_values_is_error(self, outdir):
        out = os.path.join(outdir, "out")
        r = _run("--si", "--time", "1", "--size", str(TEST_WIDTH), "240", "160", outname=out)
        assert r.returncode != 0

    # -- output size box (one value = longest side) --

    def test_size_box_wide(self, outdir):
        out = os.path.join(outdir, "out")
        r = _run("--si", "--time", "1", "--size", "400", outname=out)
        assert r.returncode == 0, r.stderr
        assert png_size(out + ".png") == (400, 145)

    def test_size_box_tall(self, outdir, fixtures):
        out = os.path.join(outdir, "out")
        r, _ = _inspect("--si", "--size", "400", outname=out,
                        state=os.path.join(fixtures, "static_state.pvsm"), datadir=None)
        assert r.returncode == 0, r.stderr
        assert png_size(out + ".png") == (267, 400)

    def test_size_two_values_exact(self, outdir):
        out = os.path.join(outdir, "out")
        r = _run("--size", "640", "480", "--si", outname=out)
        assert r.returncode == 0, r.stderr
        assert png_size(out + ".png") == (640, 480)

    def test_image_resolution_box(self, outdir):
        out = os.path.join(outdir, "out")
        r = _run("--view", "1", "--si", "--time", "1", "--size", "400",
                 "--image-resolution", "300", outname=out)
        assert r.returncode == 0, r.stderr
        assert max(png_size(out + ".png")) == 300

    # -- --image-resolution --

    def test_image_resolution_single_value(self, outdir):
        out = os.path.join(outdir, "out")
        r = _run("--si", "--time", "1", "--size", str(TEST_WIDTH),
                 "--image-resolution", "640", outname=out)
        assert r.returncode == 0, r.stderr

    def test_image_resolution_two_values(self, outdir):
        out = os.path.join(outdir, "out")
        r = _run("--si", "--time", "1", "--size", str(TEST_WIDTH),
                 "--image-resolution", "640", "360", outname=out)
        assert r.returncode == 0, r.stderr

    def test_image_resolution_three_values_is_error(self, outdir):
        out = os.path.join(outdir, "out")
        r = _run("--si", "--time", "1",
                 "--image-resolution", "640", "360", "180", outname=out)
        assert r.returncode != 0

    # -- palette aliases --

    @pytest.mark.parametrize("alias", ["white", "black"])
    def test_palette_alias(self, alias, outdir):
        out = os.path.join(outdir, "out")
        r = _run("--si", "--time", "1", "--size", str(TEST_WIDTH),
                 "--palette", alias, outname=out)
        assert r.returncode == 0, r.stderr

    @pytest.mark.parametrize("alias", ["white", "black"])
    def test_output_palette_alias(self, alias, outdir):
        out = os.path.join(outdir, "out")
        r = _run("--si", "--time", "1", "--size", str(TEST_WIDTH),
                 "--output-palette", alias, outname=out)
        assert r.returncode == 0, r.stderr

    # -- animation options --

    def test_frame_stride(self, outdir):
        out = os.path.join(outdir, "out")
        r = _run("--sa", "--size", str(TEST_WIDTH),
                 "--frame-start", "0", "--frame-end", "4", "--frame-stride", "2",
                 outname=out)
        assert r.returncode == 0, r.stderr
        assert os.path.isfile(out + ".mp4")

    def test_frame_start_nonzero(self, outdir):
        out = os.path.join(outdir, "out")
        r = _run("--sa", "--size", str(TEST_WIDTH),
                 "--frame-start", "2", "--frame-end", "4", outname=out)
        assert r.returncode == 0, r.stderr
        assert os.path.isfile(out + ".mp4")

    def test_animation_format_png(self, outdir):
        out = os.path.join(outdir, "out")
        r = _run("--sa", "--size", str(TEST_WIDTH),
                 "--frame-start", "0", "--frame-end", "2",
                 "--animation-format", "png", outname=out)
        assert r.returncode == 0, r.stderr

    def test_framerate(self, outdir):
        out = os.path.join(outdir, "out")
        r = _run("--sa", "--size", str(TEST_WIDTH),
                 "--frame-start", "0", "--frame-end", "2",
                 "--framerate", "24", outname=out)
        assert r.returncode == 0, r.stderr

    def test_explicit_bitrate(self, outdir):
        out = os.path.join(outdir, "out")
        r = _run("--sa", "--size", str(TEST_WIDTH),
                 "--frame-start", "0", "--frame-end", "2",
                 "--bitrate", "1000000", outname=out)
        assert r.returncode == 0, r.stderr

    # -- misc options --

    def test_filenames_mapping(self, outdir):
        out = os.path.join(outdir, "out")
        pvd_path = os.path.join(DATA, "radial_wave.pvd").replace("\\", "/")
        csv_path = os.path.join(DATA, "probe_points.csv").replace("\\", "/")
        filenames_arg = "{{'radial_wave.pvd': '{}', 'probe_points.csv': '{}'}}".format(
            pvd_path, csv_path)
        cmd = [
            "pvbatch", SCRIPT, STATE,
            "--filenames", filenames_arg,
            "--si", "--time", "1", "--size", str(TEST_WIDTH),
            "-o", out,
        ]
        r = subprocess.run(cmd, capture_output=True, text=True, cwd=ROOT, timeout=600)
        assert r.returncode == 0, r.stderr
        assert os.path.isfile(out + ".png")

    def test_no_font_scaling(self, outdir):
        out = os.path.join(outdir, "out")
        r = _run("--si", "--time", "1", "--size", str(TEST_WIDTH),
                 "--no-font-scaling", outname=out)
        assert r.returncode == 0, r.stderr

    def test_suffix_adds_timestamp(self, outdir):
        out = os.path.join(outdir, "out")
        r = _run("--si", "--time", "1", "--size", str(TEST_WIDTH),
                 "--suffix", outname=out)
        assert r.returncode == 0, r.stderr
        files = [f for f in os.listdir(outdir) if f.endswith(".png")]
        assert files[0] != "out.png"  # a timestamp suffix was appended

    def test_layout_index_1(self, outdir):
        out = os.path.join(outdir, "out")
        r = _run("--si", "--time", "1", "--size", str(TEST_WIDTH),
                 "--layout", "1", outname=out)
        assert r.returncode == 0, r.stderr

    def test_invalid_layout_index_fails(self, outdir):
        out = os.path.join(outdir, "out")
        r = _run("--si", "--time", "1", "--layout", "99", outname=out)
        assert r.returncode != 0

    def test_list_layouts(self, outdir):
        out = os.path.join(outdir, "out")
        r = _run("--list-layouts", "--si", "--time", "1", "--size", str(TEST_WIDTH), outname=out)
        assert r.returncode == 0, r.stderr
        assert os.path.isfile(out + ".png")

    def test_list_views(self, outdir):
        out = os.path.join(outdir, "out")
        r = _run("--list-views", "--si", "--time", "1", "--size", str(TEST_WIDTH), outname=out)
        assert r.returncode == 0, r.stderr
        assert os.path.isfile(out + ".png")

    # -- --time --

    def test_time_start(self, outdir):
        out = os.path.join(outdir, "out")
        r = _run("--si", "--size", str(TEST_WIDTH), "--time", "0", outname=out)
        assert r.returncode == 0, r.stderr
        assert os.path.isfile(out + ".png")

    def test_time_mid(self, outdir):
        out = os.path.join(outdir, "out")
        r = _run("--si", "--size", str(TEST_WIDTH), "--time", "5", outname=out)
        assert r.returncode == 0, r.stderr
        assert os.path.isfile(out + ".png")

    def test_time_end(self, outdir):
        out = os.path.join(outdir, "out")
        r = _run("--si", "--size", str(TEST_WIDTH), "--time", "10", outname=out)
        assert r.returncode == 0, r.stderr
        assert os.path.isfile(out + ".png")

    def test_time_default_is_end_time(self, outdir):
        # Without --time the script should use the end time (10.0) and succeed.
        out = os.path.join(outdir, "out")
        r = _run("--si", "--size", str(TEST_WIDTH), outname=out)
        assert r.returncode == 0, r.stderr
        assert os.path.isfile(out + ".png")

    def test_time_fractional(self, outdir):
        out = os.path.join(outdir, "out")
        r = _run("--si", "--size", str(TEST_WIDTH), "--time", "2.5", outname=out)
        assert r.returncode == 0, r.stderr
        assert os.path.isfile(out + ".png")

    # -- --view --

    def test_view_1(self, outdir):
        # The test state has 3 views; --view 1 should render the first view.
        out = os.path.join(outdir, "out")
        r = _run("--si", "--time", "1", "--size", str(TEST_WIDTH),
                 "--view", "1", outname=out)
        assert r.returncode == 0, r.stderr
        assert os.path.isfile(out + ".png")

    def test_view_0_renders_all(self, outdir):
        # --view 0 (default) renders the whole layout.
        out = os.path.join(outdir, "out")
        r = _run("--si", "--time", "1", "--size", str(TEST_WIDTH),
                 "--view", "0", outname=out)
        assert r.returncode == 0, r.stderr
        assert os.path.isfile(out + ".png")

    def test_view_with_image_resolution_single_value(self, outdir):
        out = os.path.join(outdir, "out")
        r = _run("--si", "--time", "1", "--view", "2",
                 "--image-resolution", "640", outname=out)
        assert r.returncode == 0, r.stderr
        assert os.path.isfile(out + ".png")

    def test_view_out_of_range_fails(self, outdir):
        out = os.path.join(outdir, "out")
        r = _run("--si", "--time", "1", "--size", str(TEST_WIDTH),
                 "--view", "99", outname=out)
        assert r.returncode != 0

    def test_inspect_harness_reports_defaults(self, outdir):
        r, rep = _inspect("--time", "1", "--size", "320",
                          outname=os.path.join(outdir, "out"))
        assert r.returncode == 0, r.stderr
        assert rep["time"] == 1.0 and len(rep["timesteps"]) == 21
        assert rep["layout_size"][0] == 320
        assert len(rep["colorbars"]) == 1 and len(rep["cameras"]) == 1


# ----------------------------------------------------------------
# Unit tests — apply_sym
# ----------------------------------------------------------------

class TestApplySym:

    def test_positive_range(self):
        assert apply_sym(1.0, 3.0) == (-3.0, 3.0)

    def test_negative_dominant(self):
        assert apply_sym(-4.0, 1.0) == (-4.0, 4.0)

    def test_already_symmetric(self):
        assert apply_sym(-5.0, 5.0) == (-5.0, 5.0)

    def test_zero(self):
        assert apply_sym(0.0, 0.0) == (0.0, 0.0)

    def test_asymmetric_favours_larger_abs(self):
        lo, hi = apply_sym(-2.0, 7.0)
        assert lo == -7.0 and hi == 7.0


@pytest.mark.parametrize("mode, component, n_components, expected", [
    ("Magnitude", 2, 3, -1),   # a component number left over from an earlier selection
    ("Component", 2, 3, 2),
    ("Component", 0, 2, 0),
    ("Component", 2, 1, -1),   # scalar: -1 is its signed range
])
def test_shown_component(mode, component, n_components, expected):
    lut = SimpleNamespace(VectorMode=mode, VectorComponent=component)
    assert pvrender.shown_component(lut, n_components, SimpleNamespace(), "POINTS") == expected


@pytest.mark.parametrize("field_assoc, representation, interpolate, categories, expected", [
    ("POINTS", "Surface", 1, 0, -1),
    ("POINTS", "Wireframe", 1, 0, -1),
    ("POINTS", "Surface", 0, 0, 1),
    ("POINTS", "Surface", 1, 1, 1),
    ("CELLS", "Surface", 1, 0, 1),
    ("POINTS", "Point Gaussian", 1, 0, 1),
    ("POINTS", "3D Glyphs", 1, 0, 1),
    ("POINTS", "Slice", 1, 0, 1),
])
def test_shown_component_missing_in_array(field_assoc, representation, interpolate, categories,
                                          expected):
    """Component 2 of a 2-component array: what ParaView 6.2 draws (checked by rendering)."""
    lut = SimpleNamespace(VectorMode="Component", VectorComponent=2,
                          InterpretValuesAsCategories=categories)
    rep = SimpleNamespace(InterpolateScalarsBeforeMapping=interpolate,
                          Representation=representation)
    assert pvrender.shown_component(lut, 2, rep, field_assoc) == expected


# ----------------------------------------------------------------
# Integration tests — colorbars (require pvbatch)
# ----------------------------------------------------------------

@pytestmark_pvbatch
@pytest.mark.integration
class TestColorbars:
    """
    The test state has exactly one colorbar (index 1).
    All tests that should succeed check returncode == 0.
    All tests that should fail check returncode != 0.
    """

    # -- --list-colorbars --

    def test_list_colorbars(self, outdir):
        out = os.path.join(outdir, "out")
        r = _run("--list-colorbars", "--si", "--time", "1", "--size", str(TEST_WIDTH), outname=out)
        assert r.returncode == 0, r.stderr
        assert os.path.isfile(out + ".png")

    # -- --list-colormaps --

    def test_list_colormaps(self, outdir):
        out = os.path.join(outdir, "out")
        r = _run("--list-colormaps", "--si", "--time", "1", "--size", str(TEST_WIDTH), outname=out)
        assert r.returncode == 0, r.stderr
        assert os.path.isfile(out + ".png")
        # Verify the header and at least one known preset name appear in stdout
        assert "Available colormaps" in r.stdout
        assert "Viridis" in r.stdout

    # -- --cb-discretize --

    def test_cb_discretize(self, outdir):
        out = os.path.join(outdir, "out")
        r = _run("--cb-discretize", "1", "17",
                 "--si", "--time", "1", "--size", str(TEST_WIDTH), outname=out)
        assert r.returncode == 0, r.stderr
        assert os.path.isfile(out + ".png")

    def test_cb_discretize_256(self, outdir):
        out = os.path.join(outdir, "out")
        r = _run("--cb-discretize", "1", "256",
                 "--si", "--time", "1", "--size", str(TEST_WIDTH), outname=out)
        assert r.returncode == 0, r.stderr
        assert os.path.isfile(out + ".png")

    @pytest.mark.parametrize("name", ["Viridis", "viridis (matplotlib)"])
    def test_cb_discretize_with_colormap(self, outdir, name):
        out = os.path.join(outdir, "out")
        r = _run("--cb-colormap", "1", name, "--cb-discretize", "1", "8",
                 "--si", "--time", "1", "--size", str(TEST_WIDTH), outname=out)
        assert r.returncode == 0, r.stderr
        assert os.path.isfile(out + ".png")

    def test_cb_discretize_steps_too_small_fails(self, outdir):
        out = os.path.join(outdir, "out")
        r = _run("--cb-discretize", "1", "1",
                 "--si", "--time", "1", "--size", str(TEST_WIDTH), outname=out)
        assert r.returncode != 0

    def test_cb_discretize_invalid_index_fails(self, outdir):
        out = os.path.join(outdir, "out")
        r = _run("--cb-discretize", "99", "17",
                 "--si", "--time", "1", "--size", str(TEST_WIDTH), outname=out)
        assert r.returncode != 0

    # -- --cb-range --

    def test_cb_range_explicit(self, outdir):
        out = os.path.join(outdir, "out")
        r = _run("--cb-range", "1", "0", "1",
                 "--si", "--time", "1", "--size", str(TEST_WIDTH), outname=out)
        assert r.returncode == 0, r.stderr
        assert os.path.isfile(out + ".png")

    def test_cb_range_negative_values(self, outdir):
        out = os.path.join(outdir, "out")
        r = _run("--cb-range", "1", "-1", "1",
                 "--si", "--time", "1", "--size", str(TEST_WIDTH), outname=out)
        assert r.returncode == 0, r.stderr

    def test_cb_range_out_of_bounds_fails(self, outdir):
        out = os.path.join(outdir, "out")
        r = _run("--cb-range", "99", "0", "1",
                 "--si", "--time", "1", outname=out)
        assert r.returncode != 0

    # -- --cb-data-range-all --

    def test_cb_data_range_all_image(self, outdir):
        out = os.path.join(outdir, "out")
        r = _run("--cb-data-range-all", "1",
                 "--si", "--time", "1", "--size", str(TEST_WIDTH), outname=out)
        assert r.returncode == 0, r.stderr
        assert os.path.isfile(out + ".png")

    def test_cb_data_range_all_sym_image(self, outdir):
        out = os.path.join(outdir, "out")
        r = _run("--cb-data-range-all", "1", "--cb-sym", "1",
                 "--si", "--time", "1", "--size", str(TEST_WIDTH), outname=out)
        assert r.returncode == 0, r.stderr
        assert os.path.isfile(out + ".png")

    # -- --cb-data-range-clamp --

    def test_cb_data_range_clamp_image(self, outdir):
        out = os.path.join(outdir, "out")
        r = _run("--cb-data-range-clamp", "1",
                 "--si", "--time", "1", "--size", str(TEST_WIDTH), outname=out)
        assert r.returncode == 0, r.stderr
        assert os.path.isfile(out + ".png")

    def test_cb_data_range_clamp_animation(self, outdir):
        out = os.path.join(outdir, "out")
        r = _run("--cb-data-range-clamp", "1",
                 "--sa", "--size", str(TEST_WIDTH), "--frame-start", "0", "--frame-end", "2",
                 outname=out)
        assert r.returncode == 0, r.stderr
        assert os.path.isfile(out + ".mp4")

    def test_cb_data_range_clamp_sym_animation(self, outdir):
        out = os.path.join(outdir, "out")
        r = _run("--cb-data-range-clamp", "1", "--cb-sym", "1",
                 "--sa", "--size", str(TEST_WIDTH), "--frame-start", "0", "--frame-end", "2",
                 outname=out)
        assert r.returncode == 0, r.stderr
        assert os.path.isfile(out + ".mp4")

    # -- --cb-data-range-grow --

    def test_cb_data_range_grow_image(self, outdir):
        out = os.path.join(outdir, "out")
        r = _run("--cb-data-range-grow", "1",
                 "--si", "--time", "1", "--size", str(TEST_WIDTH), outname=out)
        assert r.returncode == 0, r.stderr
        assert os.path.isfile(out + ".png")

    def test_cb_data_range_grow_animation(self, outdir):
        out = os.path.join(outdir, "out")
        r = _run("--cb-data-range-grow", "1",
                 "--sa", "--size", str(TEST_WIDTH), "--frame-start", "0", "--frame-end", "2",
                 outname=out)
        assert r.returncode == 0, r.stderr
        assert os.path.isfile(out + ".mp4")

    def test_cb_data_range_grow_sym_animation(self, outdir):
        out = os.path.join(outdir, "out")
        r = _run("--cb-data-range-grow", "1", "--cb-sym", "1",
                 "--sa", "--size", str(TEST_WIDTH), "--frame-start", "0", "--frame-end", "2",
                 outname=out)
        assert r.returncode == 0, r.stderr
        assert os.path.isfile(out + ".mp4")

    # -- Conflict / error cases --

    def test_cb_sym_without_data_range_fails(self, outdir):
        out = os.path.join(outdir, "out")
        r = _run("--cb-sym", "1", "--si", "--time", "1", outname=out)
        assert r.returncode != 0

    def test_cb_range_and_data_range_all_conflict_fails(self, outdir):
        out = os.path.join(outdir, "out")
        r = _run("--cb-range", "1", "0", "1", "--cb-data-range-all", "1",
                 "--si", "--time", "1", outname=out)
        assert r.returncode != 0

    def test_cb_data_range_all_and_clamp_conflict_fails(self, outdir):
        out = os.path.join(outdir, "out")
        r = _run("--cb-data-range-all", "1", "--cb-data-range-clamp", "1",
                 "--si", "--time", "1", outname=out)
        assert r.returncode != 0

    # -- --cb-colormap --

    def test_cb_colormap_cool_to_warm(self, outdir):
        # Also exercises case-insensitive matching ("cool to warm" vs "Cool to Warm")
        out = os.path.join(outdir, "out")
        r = _run("--cb-colormap", "1", "cool to warm",
                 "--si", "--time", "1", "--size", str(TEST_WIDTH), outname=out)
        assert r.returncode == 0, r.stderr
        assert os.path.isfile(out + ".png")

    def test_cb_colormap_with_data_range_all(self, outdir):
        out = os.path.join(outdir, "out")
        r = _run("--cb-colormap", "1", "Cool to Warm", "--cb-data-range-all", "1",
                 "--si", "--time", "1", "--size", str(TEST_WIDTH), outname=out)
        assert r.returncode == 0, r.stderr

    def test_cb_colormap_unknown_fails(self, outdir):
        out = os.path.join(outdir, "out")
        r = _run("--cb-colormap", "1", "does_not_exist_xyz",
                 "--si", "--time", "1", outname=out)
        assert r.returncode != 0

    def test_cb_colormap_out_of_bounds_fails(self, outdir):
        out = os.path.join(outdir, "out")
        r = _run("--cb-colormap", "99", "Cool to Warm",
                 "--si", "--time", "1", outname=out)
        assert r.returncode != 0

    # -- argument robustness --

    def test_layout_zero_fails(self, outdir):
        r = _run("--layout", "0", "--size", "320", outname=os.path.join(outdir, "out"))
        assert r.returncode != 0
        assert "error:" in r.stderr

    def test_frame_start_beyond_end_fails(self, outdir):
        r = _run("--sa", "--frame-start", "50", "--animation-format", "png",
                 "--size", "320", outname=os.path.join(outdir, "out"))
        assert r.returncode != 0
        assert "error:" in r.stderr
        assert r.returncode != 139

    def test_dotted_outname_kept(self, outdir):
        out = os.path.join(outdir, "run_1.5")
        r = _run("--si", "--size", "320", outname=out)
        assert r.returncode == 0, r.stderr
        assert os.path.isfile(out + ".png")

    def test_cb_range_non_numeric_fails(self, outdir):
        r = _run("--si", "--cb-range", "1", "abc", "5", "--size", "320",
                 outname=os.path.join(outdir, "out"))
        assert r.returncode != 0
        assert "Traceback" not in r.stderr


@pytestmark_pvbatch
@pytest.mark.integration
class TestColorbarComponentRange:
    """--cb-data-range-* take the range of what the colorbar shows. component_state shows Z
    of a vector: [-2, 1] at t = 0, [-1, 3] at t = 1, [-5, 2] at t = 2; X and Y are +-100."""

    def _range(self, outdir, fixtures, state, *flags):
        r, rep = _inspect("--size", "160", *flags, outname=os.path.join(outdir, "o"),
                          state=os.path.join(fixtures, state), datadir=None)
        assert r.returncode == 0, r.stderr
        assert "warning:" not in r.stderr  # no source is skipped
        return rep["colorbars"][0]["range"]

    @pytest.mark.parametrize("flags, expected", [
        (("--cb-data-range-all", "1"), [-5, 3]),
        (("--cb-data-range-clamp", "1"), [-1, 3]),
        (("--cb-data-range-grow", "1"), [-2, 3]),
        (("--cb-data-range-clamp", "1", "--cb-sym", "1"), [-3, 3]),
    ])
    def test_component(self, outdir, fixtures, flags, expected):
        got = self._range(outdir, fixtures, "component_state.pvsm", "--si", "--time", "1", *flags)
        assert got == pytest.approx(expected)

    def test_component_in_animation(self, outdir, fixtures):
        # the range left by the last frame, t = 2
        got = self._range(outdir, fixtures, "component_state.pvsm", "--sa",
                          "--animation-format", "png", "--cb-data-range-clamp", "1")
        assert got == pytest.approx([-5, 2])

    # LoadState of ParaView 6.0 crashes if a color map selects a component that the array lacks
    crashes_6_0 = pytest.mark.skipif(PVBATCH_VERSION == (6, 0), reason="ParaView 6.0 crashes")

    @pytest.mark.parametrize("state, expected", [
        pytest.param("scalar_component_state.pvsm", [-8, 6], marks=crashes_6_0),
        ("magnitude_state.pvsm", [math.sqrt(20001), math.sqrt(20025)]),
        # component 2 of a 2-component array is drawn by the magnitude or by component 1
        pytest.param("missing_component_state.pvsm", [100, math.sqrt(10049)], marks=crashes_6_0),
        pytest.param("missing_component_direct_state.pvsm", [-7, 4], marks=crashes_6_0),
    ])
    def test_without_the_selected_component(self, outdir, fixtures, state, expected):
        got = self._range(outdir, fixtures, state, "--si", "--cb-data-range-all", "1")
        assert got == pytest.approx(expected)


@pytestmark_pvbatch
@pytest.mark.integration
class TestColorbarsOfSameName:
    """same_name_state.pvsm: three colorbars of arrays named V, each with its own data.

        t    1: points, magnitude    2: points, Z, separate color map    3: cells
        0    [ 5, 10]                [-2, 1]                             [7, 7]
        1    [10, 20]                [-1, 3]                             [7, 7]
        2    [15, 30]                [-5, 2]                             [7, 7]

    Colorbars 1 and 3 use one color map. The source of 3 also has point data V = 1000."""

    def _ranges(self, outdir, fixtures, *flags):
        r, rep = _inspect("--size", "320", *flags, outname=os.path.join(outdir, "o"),
                          state=os.path.join(fixtures, "same_name_state.pvsm"), datadir=None)
        assert r.returncode == 0, r.stderr
        assert len(rep["colorbars"]) == 3
        return [cb["range"] for cb in rep["colorbars"]], r

    @pytest.mark.parametrize("mode, first, second", [
        ("all", [5, 30], [-5, 3]),
        ("clamp", [10, 20], [-1, 3]),
        ("grow", [5, 20], [-2, 3]),
    ])
    def test_separate_color_map(self, outdir, fixtures, mode, first, second):
        got, r = self._ranges(outdir, fixtures, "--si", "--time", "1",
                              f"--cb-data-range-{mode}", "1", "2")
        assert got[0] == pytest.approx(first)
        assert got[1] == pytest.approx(second)
        assert "warning:" not in r.stderr

    def test_separate_color_map_in_animation(self, outdir, fixtures):
        # the ranges left by the last frame, t = 2
        got, _ = self._ranges(outdir, fixtures, "--sa", "--animation-format", "png",
                              "--cb-data-range-clamp", "1", "2")
        assert got[0] == pytest.approx([15, 30])
        assert got[1] == pytest.approx([-5, 2])

    def test_static_ranges_on_one_color_map(self, outdir, fixtures):
        got, r = self._ranges(outdir, fixtures, "--list-colorbars", "--cb-data-range-all", "1", "3")
        assert got[2] == pytest.approx([7, 7], abs=0.01)  # ParaView widens a constant range
        assert "colorbar 1 uses the color map of colorbar 3" in r.stderr
        rows = [line for line in r.stdout.splitlines() if " V " in line]
        assert "color map" not in rows[0]
        assert "(separate color map)" in rows[1]
        assert "(color map of 1)" in rows[2]

    def test_per_frame_ranges_on_one_color_map(self, outdir, fixtures):
        # t = 2 is outside the frame window, so the ranges are computed twice
        got, r = self._ranges(outdir, fixtures, "--si", "--time", "2", "--frame-end", "1",
                              "--cb-data-range-clamp", "1", "3")
        assert got[0] == pytest.approx([15, 30])
        assert r.stderr.count("colorbar 3 uses the color map of colorbar 1") == 1


@pytestmark_pvbatch
@pytest.mark.integration
class TestColorbarShare:
    """--cb-share on shared_colorbar_state.pvsm. Colorbar 1: the z displacement (points),
    colorbar 2: W = 3 z + 1 (points), colorbar 3: cell data with the name and therefore the
    lookup table of colorbar 1, constant 10."""

    def _ranges(self, outdir, fixtures, *extra, name="o"):
        r, rep = _inspect(*extra, "--size", "320", outname=os.path.join(outdir, name),
                          state=os.path.join(fixtures, "shared_colorbar_state.pvsm"),
                          datadir=None)
        assert r.returncode == 0, r.stderr
        return [cb["range"] for cb in rep["colorbars"]], r

    def test_common_range_and_sym(self, outdir, fixtures):
        flags = ["--cb-data-range-all", "1", "2"]
        own, _ = self._ranges(outdir, fixtures, *flags, name="own")
        lo, hi = min(own[0][0], own[1][0]), max(own[0][1], own[1][1])
        assert own[0] != pytest.approx(own[1])
        shared, r = self._ranges(outdir, fixtures, *flags, "--cb-share", "1", "2",
                                 name="shared")
        assert shared[0] == pytest.approx([lo, hi]) == shared[1]
        assert "--cb-share" not in r.stderr
        sym, _ = self._ranges(outdir, fixtures, *flags, "--cb-share", "1", "2",
                              "--cb-sym", "1", "2", "--si", name="sym")
        a = max(abs(lo), abs(hi))
        assert sym[0] == pytest.approx([-a, a]) == sym[1]
        assert os.path.isfile(os.path.join(outdir, "sym.png"))

    def test_group_wins_over_colorbar_with_same_color_map(self, outdir, fixtures):
        own, _ = self._ranges(outdir, fixtures, "--cb-data-range-all", "1", "2", name="own")
        lo, hi = min(own[0][0], own[1][0]), max(own[0][1], own[1][1])
        ranges, _ = self._ranges(outdir, fixtures, "--cb-data-range-all", "1", "2", "3",
                                 "--cb-share", "1", "2", name="shared")
        assert ranges[0] == pytest.approx([lo, hi]) == ranges[1]

    def test_single_index_fails(self, outdir):
        r = _run("--cb-data-range-all", "1", "--cb-share", "1", "--size", "320",
                 outname=os.path.join(outdir, "out"))
        assert r.returncode != 0
        assert "two different indices" in r.stderr
        assert "Traceback" not in r.stderr


# ----------------------------------------------------------------
# Integration tests — data-path checks and generated states (require pvbatch)
# ----------------------------------------------------------------

@pytestmark_pvbatch
@pytest.mark.integration
class TestDataPaths:
    """Missing data files and the template-run fallback (reader left outside --datadir)."""

    def test_missing_datadir_file_fails(self, outdir, fixtures):
        r, _ = _inspect("--si", "--size", "320", outname=os.path.join(outdir, "out"),
                        state=os.path.join(fixtures, "interp_state.pvsm"),
                        datadir=os.path.join(fixtures, "data_missing_step"))
        assert r.returncode != 0
        assert "radial_wave_0_7.vtp" in r.stderr
        assert "Traceback" not in r.stderr

    def test_fallback_outside_datadir_fails(self, outdir, fixtures):
        r, _ = _inspect("--si", "--size", "320", outname=os.path.join(outdir, "out"),
                        state=os.path.join(fixtures, "interp_state.pvsm"),
                        datadir=os.path.join(fixtures, "data_partial"))
        assert r.returncode != 0
        assert "probe_points.csv" in r.stderr
        assert "--keep-path" in r.stderr
        assert "Traceback" not in r.stderr

    def test_keep_path_allows_shared_file(self, outdir, fixtures):
        out = os.path.join(outdir, "out")
        r, _ = _inspect("--keep-path", "probe_points.csv", "--si", "--size", "320",
                        outname=out,
                        state=os.path.join(fixtures, "interp_state.pvsm"),
                        datadir=os.path.join(fixtures, "data_partial"))
        assert r.returncode == 0, r.stderr
        assert os.path.isfile(out + ".png")

    def test_keep_path_unknown_reader_fails(self, outdir):
        r = _run("--keep-path", "nope.csv", "--si", "--size", "320",
                 outname=os.path.join(outdir, "out"))
        assert r.returncode != 0
        assert "nope.csv" in r.stderr
        assert "Traceback" not in r.stderr

    def test_keep_path_unused_reader_ok(self, outdir):
        # View 1 (XY chart of PlotOverLine) is fed only by the PVD, so the
        # CSV reader exists but is unused; naming it in --keep-path is accepted silently.
        out = os.path.join(outdir, "out")
        r = _run("--view", "1", "--keep-path", "probe_points.csv", "--si", "--size", "320",
                 outname=out)
        assert r.returncode == 0, r.stderr
        assert "error:" not in r.stderr
        assert os.path.isfile(out + ".png")

    def test_list_readers_used_flags(self, outdir):
        # Scoping: only readers upstream of a drawn representation in the rendered view
        # count as used. View 1 uses the PVD only; view 2 (quartile chart of
        # PlotDataOverTime <- ResampleWithDataset <- TableToPoints/PVD) uses both.
        def used_flags(view):
            r = _run("--view", view, "--list-readers", "--size", "320",
                     outname=os.path.join(outdir, "out"))
            assert r.returncode == 0, r.stderr
            flags = {}
            for line in r.stdout.splitlines():
                fields = line.split()
                if len(fields) >= 3 and fields[1] in ("radial_wave.pvd", "probe_points.csv"):
                    flags[fields[1]] = fields[2]
            return flags

        assert used_flags("1") == {"radial_wave.pvd": "yes", "probe_points.csv": "no"}
        assert used_flags("2") == {"radial_wave.pvd": "yes", "probe_points.csv": "yes"}

    def test_list_readers_chart_rule(self, outdir, fixtures):
        # Chart rule: the CSV's chart representation is visible but has no series, so it
        # draws nothing and its reader is unused.
        r, _ = _inspect("--list-readers", "--size", "320", outname=os.path.join(outdir, "out"),
                        state=os.path.join(fixtures, "chart_state.pvsm"), datadir=None)
        assert r.returncode == 0, r.stderr
        flags = {f[1]: f[2] for f in (line.split() for line in r.stdout.splitlines())
                 if len(f) >= 3 and f[1] in ("radial_wave.pvd", "probe_points.csv")}
        assert flags == {"radial_wave.pvd": "yes", "probe_points.csv": "no"}

    def test_filenames_missing_unused_csv_ok(self, outdir):
        # Missing-data scope: the state's CSV path doesn't exist, but view 1 doesn't use it.
        out = os.path.join(outdir, "out")
        pvd_path = os.path.join(DATA, "radial_wave.pvd").replace("\\", "/")
        cmd = ["pvbatch", SCRIPT, STATE,
               "--filenames", "{{'radial_wave.pvd': '{}'}}".format(pvd_path),
               "--view", "1", "--si", "--size", "320", "-o", out]
        r = subprocess.run(cmd, capture_output=True, text=True, cwd=ROOT, timeout=600)
        assert r.returncode == 0, r.stderr
        assert "error:" not in r.stderr
        assert os.path.isfile(out + ".png")

    def test_allow_missing_data_warns(self, outdir, fixtures):
        out = os.path.join(outdir, "out")
        r, _ = _inspect("--allow-missing-data", "--si", "--size", "320", outname=out,
                        state=os.path.join(fixtures, "interp_state.pvsm"),
                        datadir=os.path.join(fixtures, "data_missing_step"))
        assert r.returncode == 0, r.stderr
        assert "warning:" in r.stderr
        assert "radial_wave_0_7.vtp" in r.stderr

    def test_filenames_unmapped_missing_csv_fails(self, outdir):
        # Only the PVD is mapped; the state's CSV path does not exist.
        pvd_path = os.path.join(DATA, "radial_wave.pvd").replace("\\", "/")
        cmd = ["pvbatch", SCRIPT, STATE,
               "--filenames", "{{'radial_wave.pvd': '{}'}}".format(pvd_path),
               "--si", "--size", "320", "-o", os.path.join(outdir, "out")]
        r = subprocess.run(cmd, capture_output=True, text=True, cwd=ROOT, timeout=600)
        assert r.returncode != 0
        assert "probe_points.csv" in r.stderr
        assert "Traceback" not in r.stderr

    def test_list_readers(self, outdir):
        r = _run("--list-readers", "--size", "320", outname=os.path.join(outdir, "out"))
        assert r.returncode == 0, r.stderr
        assert "radial_wave.pvd" in r.stdout
        assert "probe_points.csv" in r.stdout

    def test_static_state_renders(self, outdir, fixtures):
        # A static data set (no time steps) renders an image and an
        # animation, and --cb-data-range-all works on it.
        out = os.path.join(outdir, "out")
        r, rep = _inspect("--si", "--sa", "--animation-format", "png",
                          "--cb-data-range-all", "1", "--size", "320", outname=out,
                          state=os.path.join(fixtures, "static_state.pvsm"), datadir=None)
        assert r.returncode == 0, r.stderr
        assert os.path.isfile(out + ".png")
        assert rep["timesteps"] == []
        lo, hi = rep["colorbars"][0]["range"]
        assert lo < hi



@pytestmark_pvbatch
@pytest.mark.integration
class TestSequenceScene:
    """A state whose animation scene is in PlayMode 'Sequence' (static data, 10 frames):
    the frame window counts the scene's frames, not the data time steps."""

    def _sa(self, outdir, fixtures, *extra):
        out = os.path.join(outdir, "out")
        r = subprocess.run(
            ["pvbatch", SCRIPT, os.path.join(fixtures, "sequence_state.pvsm"), "-o", out,
             "--sa", "--animation-format", "png", "--size", "160"] + list(extra),
            capture_output=True, text=True, cwd=ROOT, timeout=600)
        pngs = sorted(f for f in os.listdir(outdir) if f.lower().endswith(".png"))
        return r, pngs

    def test_sequence_no_flags_writes_all_frames(self, outdir, fixtures):
        r, pngs = self._sa(outdir, fixtures)
        assert r.returncode == 0, r.stderr
        assert len(pngs) == 10, pngs

    def test_sequence_frame_end_last(self, outdir, fixtures):
        r, pngs = self._sa(outdir, fixtures, "--frame-end", "9")
        assert r.returncode == 0, r.stderr
        assert len(pngs) == 10, pngs

    def test_sequence_frame_end_beyond_fails(self, outdir, fixtures):
        r, pngs = self._sa(outdir, fixtures, "--frame-end", "10")
        assert r.returncode != 0
        assert "error:" in r.stderr
        assert pngs == []

    def test_sequence_frame_window_from_zero(self, outdir, fixtures):
        r, pngs = self._sa(outdir, fixtures, "--frame-start", "0", "--frame-end", "4")
        assert r.returncode == 0, r.stderr
        assert pngs == [f"out.{i:04d}.png" for i in range(5)]

    def test_sequence_frame_window_inner(self, outdir, fixtures):
        # ParaView 6.1 skips frame start + 1 of a 'Sequence' window that starts after frame
        # 0, so only the file names are checked, not how many there are.
        r, pngs = self._sa(outdir, fixtures, "--frame-start", "2", "--frame-end", "5")
        assert r.returncode == 0, r.stderr
        assert pngs and pngs[0] == "out.0002.png", pngs
        assert set(pngs) <= {f"out.{i:04d}.png" for i in range(2, 6)}, pngs


@pytestmark_pvbatch
@pytest.mark.integration
@pytest.mark.parametrize("outputs", [["SaveExtracts"], ["SaveAnimation", "SaveExtracts"]])
def test_colorbar_text_and_range_match_saved_frame(outdir, fixtures, outputs):
    # The clamp ranges are computed first, which leaves the last frame's data for the first
    flags = {"SaveAnimation": ["--sa", "--animation-format", "png"], "SaveExtracts": ["--se"]}
    r, rep = _inspect(*[flag for action in outputs for flag in flags[action]], "--view", "3",
                      "--size", "320", "--frame-start", "9", "--frame-end", "11",
                      "--cb-data-range-clamp", "1", outname=os.path.join(outdir, "out"),
                      state=os.path.join(fixtures, "image_extractor_state.pvsm"))
    assert r.returncode == 0, r.stderr
    assert "Traceback" not in r.stderr   # an animation cue that fails keeps exit code 0
    assert len(os.listdir(os.path.join(outdir, "out_extracts"))) == 3
    for action in outputs:
        # The last render at a time is the saved one
        drawn = {colorbar["time"]: colorbar for colorbar in rep["drawn_colorbars"][action]}
        for key in ("text", "range"):
            # The data in radial_wave_0_9.vtp to radial_wave_0_11.vtp
            assert [drawn[t][key] for t in (4.5, 5, 5.5)] == [
                pytest.approx([-0.998193, 0.965543], abs=1e-5),
                pytest.approx([-0.999764, 0.999912], abs=1e-5),
                pytest.approx([-0.963305, 0.998205], abs=1e-5)], (action, key)


@pytestmark_pvbatch
@pytest.mark.integration
class TestStandalone:
    """A renamed copy of the script, called from another folder."""

    def _run(self, outdir, state, *extra):
        tool = os.path.join(outdir, "render tool.py")
        shutil.copy(SCRIPT, tool)
        return subprocess.run(["pvbatch", tool, state, "--size", "160", *extra],
                              capture_output=True, text=True, cwd=outdir, timeout=600)

    def test_animation_with_per_frame_range(self, outdir, fixtures):
        r = self._run(outdir, os.path.join(fixtures, "component_state.pvsm"), "--sa",
                      "--animation-format", "png", "--cb-data-range-clamp", "1", "-o", "sub/out")
        assert r.returncode == 0, r.stderr
        assert "Traceback" not in r.stderr   # an animation cue that fails keeps exit code 0
        assert len(os.listdir(os.path.join(outdir, "sub"))) == 3

    def test_missing_state_file_fails(self, outdir):
        r = self._run(outdir, "nope.pvsm")
        assert r.returncode != 0
        assert "error: state file not found" in r.stderr and "Traceback" not in r.stderr

    def test_save_state_keeps_input_file(self, outdir, fixtures):
        state = os.path.join(outdir, "scene.pvsm")
        shutil.copy(os.path.join(fixtures, "static_state.pvsm"), state)
        with open(state, "rb") as f:
            before = f.read()
        r = self._run(outdir, "scene.pvsm", "--ss", "-o", "scene")
        assert r.returncode == 0, r.stderr
        assert "Skipped saving state" in r.stdout
        with open(state, "rb") as f:
            assert f.read() == before


@pytestmark_pvbatch
@pytest.mark.integration
class TestProgrammableFilter:
    """ParaView runs the scripts of programmable filters in __main__, where they replace the
    builtins abs, all, any, divmod, max, min and sum by functions of the same name, and
    where the fixture's script sets the global names json and math to None. These tests run
    pvrender.py itself: through pv_inspect.py it is not __main__."""

    def _run(self, outdir, fixtures, *extra, state="programmable_state.pvsm"):
        out = os.path.join(outdir, "out")
        r = subprocess.run(
            ["pvbatch", SCRIPT, os.path.join(fixtures, state), "-o", out,
             "--size", "200", "200"] + list(extra),
            capture_output=True, text=True, cwd=ROOT, timeout=600)
        assert r.returncode == 0, r.stderr
        assert "Traceback" not in r.stderr   # an animation cue that fails keeps exit code 0
        return out

    def test_save_image(self, outdir, fixtures):
        out = self._run(outdir, fixtures, "--si")
        assert png_size(out + ".png") == (200, 200)

    @pytest.mark.parametrize("state", ["programmable_state.pvsm", "programmable_state.py"])
    def test_data_range_all_and_fit_camera(self, outdir, fixtures, state):
        out = self._run(outdir, fixtures, "--si", "--ss", "--fit-camera", "fit",
                        "--cb-data-range-all", "1", state=state)
        assert os.path.isfile(out + ".png")
        luts = [p for p in ET.parse(out + ".pvsm").iter("Proxy")
                if p.get("group") == "lookup_tables"]
        assert len(luts) == 1
        points = [float(e.get("value")) for e in
                  luts[0].findall("Property[@name='RGBPoints']/Element")]
        assert [points[0], points[-4]] == pytest.approx([-1.5, 1.5])

    @pytest.mark.parametrize("option", ["--cb-data-range-clamp", "--cb-data-range-grow"])
    def test_animation_with_per_frame_range(self, outdir, fixtures, option):
        self._run(outdir, fixtures, "--sa", "--animation-format", "png", option, "1")
        pngs = sorted(f for f in os.listdir(outdir) if f.endswith(".png"))
        assert pngs == [f"out.{i:04d}.png" for i in range(3)]


@pytestmark_pvbatch
@pytest.mark.integration
class TestInterpInterval:
    """--interp-interval on states with Temporal Interpolators."""

    def _args(self, fixtures, name="interp_state.pvsm"):
        # probe_points.csv lives in test/data, outside the adaptive data dir.
        return dict(state=os.path.join(fixtures, name),
                    datadir=os.path.join(fixtures, "data_adaptive"))

    def test_interp_interval_sets_all(self, outdir, fixtures):
        r, rep = _inspect("--interp-interval", "0.5", "--keep-path", "probe_points.csv",
                          "--si", "--size", "320", outname=os.path.join(outdir, "out"),
                          **self._args(fixtures))
        assert r.returncode == 0, r.stderr
        assert rep["interpolators"] == [0.5]
        exp = [0.5 * i for i in range(21)]
        assert len(rep["timesteps"]) == len(exp)
        assert all(abs(a - b) < 1e-9 for a, b in zip(rep["timesteps"], exp))

    def test_interp_interval_zero_original_steps(self, outdir, fixtures):
        r, rep = _inspect("--interp-interval", "0", "--keep-path", "probe_points.csv",
                          "--si", "--size", "320", outname=os.path.join(outdir, "out"),
                          **self._args(fixtures))
        assert r.returncode == 0, r.stderr
        exp = [10 * (i / 20) ** 2 for i in range(21)]
        assert len(rep["timesteps"]) == len(exp)
        assert all(abs(a - b) < 1e-9 for a, b in zip(rep["timesteps"], exp))

    def test_interp_interval_frame_window_counts_new_steps(self, outdir, fixtures):
        out = os.path.join(outdir, "out")
        a = self._args(fixtures)
        r = subprocess.run(
            ["pvbatch", SCRIPT, a["state"], "-d", a["datadir"], "-o", out,
             "--interp-interval", "0.25", "--keep-path", "probe_points.csv",
             "--sa", "--animation-format", "png", "--frame-end", "40", "--size", "160"],
            capture_output=True, text=True, cwd=ROOT, timeout=600)
        assert r.returncode == 0, r.stderr
        pngs = [f for f in os.listdir(outdir) if f.lower().endswith(".png")]
        assert len(pngs) == 41, pngs

    def test_interp_interval_no_interpolator_fails(self, outdir):
        r = _run("--interp-interval", "0.5", "--si", "--size", "320",
                 outname=os.path.join(outdir, "out"))
        assert r.returncode != 0
        assert "Temporal Interpolator" in r.stderr
        assert "Traceback" not in r.stderr

    def test_interp_interval_negative_fails(self, outdir):
        r = _run("--interp-interval", "-1", "--si", "--size", "320",
                 outname=os.path.join(outdir, "out"))
        assert r.returncode != 0
        assert "--interp-interval" in r.stderr
        assert "Traceback" not in r.stderr

    def test_interp_unsuppressed_warns(self, outdir, fixtures):
        out = os.path.join(outdir, "out")
        r, _ = _inspect("--interp-interval", "0.5", "--keep-path", "probe_points.csv",
                        "--si", "--size", "320", outname=out,
                        **self._args(fixtures, "interp_state_unsuppressed.pvsm"))
        assert r.returncode == 0, r.stderr
        assert "warning: these sources still add their own time steps" in r.stderr
        assert "radial_wave.pvd" in r.stderr


@pytestmark_pvbatch
@pytest.mark.integration
class TestFitCameraIntegration:
    """--fit-camera on the main state with the radial wave scaled x3 (data_big) and x0.3
    (data_small); the state's camera was set up for the unscaled data."""

    def _cam(self, outdir, fixtures, *extra, data=None, name="out"):
        datadir = DATA if data is None else os.path.join(fixtures, data)
        r, rep = _inspect("--size", "320", *extra, outname=os.path.join(outdir, name),
                          datadir=datadir)
        assert r.returncode == 0, r.stderr
        assert len(rep["cameras"]) == 1
        return rep["cameras"][0]

    @staticmethod
    def _dist(cam):
        return math.dist(cam["position"], cam["focal_point"])

    def test_no_fit_camera_unchanged(self, outdir, fixtures):
        default = self._cam(outdir, fixtures, name="default")
        big = self._cam(outdir, fixtures, data="data_big", name="big")
        assert big == default

    def test_fit_out_big_moves_back(self, outdir, fixtures):
        default = self._cam(outdir, fixtures, name="default")
        cam = self._cam(outdir, fixtures, "--fit-camera", "out", data="data_big")
        assert self._dist(cam) > self._dist(default) + 1e-6
        assert all(abs(a - b) < 1e-9 for a, b in zip(cam["focal_point"], default["focal_point"]))

    def test_fit_out_small_unchanged(self, outdir, fixtures):
        default = self._cam(outdir, fixtures, name="default")
        cam = self._cam(outdir, fixtures, "--fit-camera", "out", data="data_small")
        assert cam == default

    def test_fit_fit_small_moves_in(self, outdir, fixtures):
        default = self._cam(outdir, fixtures, name="default")
        cam = self._cam(outdir, fixtures, "--fit-camera", "fit", data="data_small")
        assert self._dist(cam) < self._dist(default) - 1e-6

    def test_fit_same_for_image_and_animation(self, outdir, fixtures):
        # Same frame window for both, so the bounds (and the fit) come from the same frames;
        # saving the animation must not move the camera per frame. The screenshot time
        # (frame 3) is inside the window: a time outside it adds its bounds to the fit.
        img = self._cam(outdir, fixtures, "--fit-camera", "fit", "--si", "--frame-end", "3",
                        "--time", "1.5", data="data_big", name="img")
        ani = self._cam(outdir, fixtures, "--fit-camera", "fit", "--sa",
                        "--animation-format", "png", "--frame-end", "3",
                        data="data_big", name="ani")
        for key in ("position", "focal_point", "view_up"):
            assert all(abs(a - b) < 1e-9 for a, b in zip(img[key], ani[key])), key
        assert abs(img["parallel_scale"] - ani["parallel_scale"]) < 1e-9

    def test_fit_static_state(self, outdir, fixtures):
        # Static data set (no time steps).
        out = os.path.join(outdir, "out")
        r, rep = _inspect("--fit-camera", "fit", "--si", "--size", "320", outname=out,
                          state=os.path.join(fixtures, "static_state.pvsm"), datadir=None)
        assert r.returncode == 0, r.stderr
        assert os.path.isfile(out + ".png")
        assert "warning:" not in r.stderr

    @pytest.mark.parametrize("mode", ["fit", "out"])
    def test_fit_2d_view(self, outdir, fixtures, mode):
        # A view in 2D interaction mode is drawn in parallel projection although its
        # CameraParallelProjection is 0: the fit must widen the parallel scale.
        flags = dict(state=os.path.join(fixtures, "view_2d_state.pvsm"), datadir=None)
        r, rep = _inspect("--size", "320", outname=os.path.join(outdir, "default"), **flags)
        assert r.returncode == 0, r.stderr
        default = rep["cameras"][0]
        assert not default["parallel"] and default["drawn_parallel"]
        assert default["parallel_scale"] == 0.3
        r, rep = _inspect("--fit-camera", mode, "--size", "320",
                          outname=os.path.join(outdir, "out"), **flags)
        assert r.returncode == 0, r.stderr
        cam = rep["cameras"][0]
        # Portrait view, so the width decides: x half-extent 0.5, 5 % margin on each side
        w, h = rep["layout_size"]
        assert cam["parallel_scale"] == pytest.approx(0.5 / (w / h * 0.9), rel=0.01)
        assert self._dist(cam) == pytest.approx(self._dist(default))

    def test_fit_scaled_rep_warns(self, outdir, fixtures):
        # The representation's Scale is [2, 1, 1]; the fit uses the data
        # bounds, so it warns (naming the representation's source) but still runs.
        r, _ = _inspect("--fit-camera", "fit", "--size", "320",
                        outname=os.path.join(outdir, "out"),
                        state=os.path.join(fixtures, "scaled_rep_state.pvsm"), datadir=None)
        assert r.returncode == 0, r.stderr
        warnings = [line for line in r.stderr.splitlines() if line.startswith("warning:")]
        assert any("Scale" in w or "transform" in w for w in warnings), r.stderr
        assert any("radial_wave_0_5.vtp" in w for w in warnings), r.stderr

    def test_fit_margin_out_of_range_fails(self, outdir):
        r = _run("--fit-camera", "fit", "--fit-margin", "60", "--size", "320",
                 outname=os.path.join(outdir, "out"))
        assert r.returncode != 0
        assert "--fit-margin" in r.stderr
        assert "Traceback" not in r.stderr


@pytestmark_pvbatch
@pytest.mark.integration
class TestScreenshotTime:
    """--save-image renders at the screenshot time T (--time, default EndTime), which can
    lie outside the frame window: a 'Sequence' scene with NumberOfFrames 1 (states written
    by pvpython scripts; the window is [StartTime]) or --time outside --frame-*. The
    screenshot's ranges and camera fit then include T; --save-animation keeps the window's.

    On the main state, frame 1 is t = 0.5 and frame 20 is t = 10 (= EndTime), so the
    window [1, 1] with T = 10 must match the window {1, 20} (--frame-stride 19)."""

    WINDOW_1 = ("--frame-start", "1", "--frame-end", "1")
    WINDOW_1_20 = ("--frame-start", "1", "--frame-end", "20", "--frame-stride", "19")
    SA = ("--sa", "--animation-format", "png")

    def _interp(self, outdir, fixtures, *extra, name="o"):
        r, rep = _inspect("--keep-path", "probe_points.csv", "--si", "--size", "160", *extra,
                          outname=os.path.join(outdir, name),
                          state=os.path.join(fixtures, "interp_state.pvsm"),
                          datadir=os.path.join(fixtures, "data_adaptive"))
        assert r.returncode == 0, r.stderr
        return rep

    def _main(self, outdir, *extra, name, datadir=DATA):
        r, rep = _inspect("--size", "160", *extra, outname=os.path.join(outdir, name),
                          datadir=datadir)
        assert r.returncode == 0, r.stderr
        return rep

    def test_sequence_scene_clamp_at_screenshot_time(self, outdir, fixtures):
        # interp_state: 'Sequence', NumberOfFrames 1, so the window is [t = 0]; T = 10
        rep = self._interp(outdir, fixtures, "--cb-data-range-clamp", "1")
        assert rep["time"] == pytest.approx(10.0)
        assert rep["colorbars"][0]["range"] == pytest.approx([-0.9967, 0.9996], abs=1e-4)

    def test_sequence_scene_grow_includes_screenshot_time(self, outdir, fixtures):
        # union of t = 0 ([-0.9455, 1.0]) and t = 10 ([-0.9967, 0.9996])
        rep = self._interp(outdir, fixtures, "--cb-data-range-grow", "1")
        assert rep["colorbars"][0]["range"] == pytest.approx([-0.9967, 1.0], abs=1e-4)

    @pytest.mark.parametrize("mode", ["all", "grow"])
    def test_plot_range_includes_screenshot_time(self, outdir, mode):
        # Line chart y: t = 0.5 reaches 0.969, t = 10 reaches 0.9996
        flags = (f"--plot-data-range-{mode}", "1", "y")
        img, ref, ani, both = (
            self._main(outdir, *flags, *extra, name=name)["plots"][0]["axes"]["Left"]
            for name, extra in (("img", ("--si",) + self.WINDOW_1),
                                ("ref", self.SA + self.WINDOW_1_20),
                                ("ani", self.SA + self.WINDOW_1),
                                ("both", ("--si",) + self.SA + self.WINDOW_1)))
        assert img["custom"] is True
        assert img["range"] == pytest.approx(ref["range"], abs=1e-9)
        assert img["range"][1] > ani["range"][1] + 1e-3
        # --save-animation keeps the window's range, also after a screenshot outside it
        assert both["range"] == pytest.approx(ani["range"], abs=1e-9)

    def test_fit_camera_includes_screenshot_time(self, outdir, fixtures):
        big = os.path.join(fixtures, "data_big")
        flags = ("--fit-camera", "fit")
        img = self._main(outdir, *flags, "--si", *self.WINDOW_1, name="img", datadir=big)
        ref = self._main(outdir, *flags, *self.SA, *self.WINDOW_1_20, name="ref", datadir=big)
        ani = self._main(outdir, *flags, *self.SA, *self.WINDOW_1, name="ani", datadir=big)
        both = self._main(outdir, *flags, "--si", *self.SA, *self.WINDOW_1, name="both",
                          datadir=big)
        img, ref, ani, both = (rep["cameras"][0] for rep in (img, ref, ani, both))
        assert img["focal_point"] != pytest.approx(ani["focal_point"], abs=1e-6)
        for key in ("position", "focal_point", "view_up"):
            assert img[key] == pytest.approx(ref[key], abs=1e-9), key
            assert both[key] == pytest.approx(ani[key], abs=1e-9), key
        assert img["parallel_scale"] == pytest.approx(ref["parallel_scale"], abs=1e-9)
        assert both["parallel_scale"] == pytest.approx(ani["parallel_scale"], abs=1e-9)


@pytestmark_pvbatch
@pytest.mark.integration
class TestNoStrayRepresentations:
    """Inspecting the pipeline must not create representations: the render view shows
    exactly what the saved state shows (probed straight after LoadState)."""

    STATE_VISIBLE = ["AnnotateTimeFilter1", "TimeStepProgressBar1", "WarpByScalar1"]

    def _check(self, rep):
        assert len(rep["cameras"]) == 1
        visible = rep["cameras"][0]["visible_sources"]
        for stray in ("PlotOverLine1", "PlotDataOverTime1", "ResampleWithDataset1"):
            assert stray not in visible
        assert visible == self.STATE_VISIBLE

    def test_render_view_shows_only_state_sources(self, outdir):
        r, rep = _inspect("--si", "--time", "1", "--size", "320",
                          outname=os.path.join(outdir, "out"))
        assert r.returncode == 0, r.stderr
        self._check(rep)

    def test_dynamic_range_does_not_create_reps(self, outdir):
        r, rep = _inspect("--cb-data-range-clamp", "1", "--sa", "--animation-format", "png",
                          "--frame-end", "2", "--size", "160",
                          outname=os.path.join(outdir, "out"))
        assert r.returncode == 0, r.stderr
        self._check(rep)


# ----------------------------------------------------------------
# Plots: axes, titles, --list-plots, --cb-title
# ----------------------------------------------------------------

def _plot_args(*extra):
    return pvrender.parse_args(["x.pvsm"] + list(extra))


def test_normalize_axis():
    assert pvrender.normalize_axis("x") == "Bottom"
    assert pvrender.normalize_axis("Y") == "Left"
    assert pvrender.normalize_axis("right") == "Right"
    assert pvrender.normalize_axis("TOP") == "Top"
    assert pvrender.normalize_axis("bottom") == "Bottom"
    with pytest.raises(argparse.ArgumentTypeError):
        pvrender.normalize_axis("z")


def test_build_plot_specs_fixed_auto_log_title():
    args = _plot_args("--plot-range", "1", "y", "-2", "2",
                      "--plot-auto", "1", "x",
                      "--plot-log", "2", "x", "on",
                      "--plot-axis-title", "1", "y", "w [m]")
    specs = pvrender.build_plot_specs(args, 2)
    assert specs[(1, "Left")]["mode"] == "fixed"
    assert (specs[(1, "Left")]["min"], specs[(1, "Left")]["max"]) == (-2.0, 2.0)
    assert specs[(1, "Left")]["title"] == "w [m]"
    assert specs[(1, "Bottom")]["mode"] == "auto"
    assert specs[(2, "Bottom")]["log"] is True
    assert specs[(2, "Bottom")]["mode"] is None


def test_build_plot_specs_empty_when_no_flags():
    assert pvrender.build_plot_specs(_plot_args(), 2) == {}


def test_build_plot_specs_x_and_bottom_merge():
    args = _plot_args("--plot-range", "1", "x", "0", "1",
                      "--plot-log", "1", "bottom", "off")
    specs = pvrender.build_plot_specs(args, 1)
    assert list(specs) == [(1, "Bottom")]
    assert specs[(1, "Bottom")]["mode"] == "fixed"
    assert specs[(1, "Bottom")]["log"] is False


def test_build_plot_specs_all_grow_sym_parsed():
    args = _plot_args("--plot-data-range-all", "1", "y", "--plot-sym", "1", "y",
                      "--plot-data-range-grow", "2", "x")
    specs = pvrender.build_plot_specs(args, 2)
    assert specs[(1, "Left")]["mode"] == "all" and specs[(1, "Left")]["sym"] is True
    assert specs[(2, "Bottom")]["mode"] == "grow" and specs[(2, "Bottom")]["sym"] is False


@pytest.mark.parametrize("flags", [
    ["--plot-range", "1", "y", "0", "1", "--plot-data-range-all", "1", "y"],
    ["--plot-data-range-all", "1", "y", "--plot-data-range-grow", "1", "left"],
    ["--plot-range", "1", "y", "0", "1", "--plot-auto", "1", "y"],
    ["--plot-sym", "1", "y"],
    ["--plot-range", "1", "y", "0", "1", "--plot-sym", "1", "y"],
    ["--plot-range", "1", "y", "1", "1"],
    ["--plot-range", "1", "y", "2", "1"],
    ["--plot-range", "1", "y", "abc", "1"],
    ["--plot-range", "0", "y", "0", "1"],
    ["--plot-range", "3", "y", "0", "1"],
    ["--plot-range", "x", "y", "0", "1"],
    ["--plot-range", "1", "z", "0", "1"],
    ["--plot-log", "1", "x", "maybe"],
    ["--plot-range", "1", "x", "0", "1", "--plot-log", "1", "x", "on"],
    ["--plot-range", "1", "x", "-1", "1", "--plot-log", "1", "x", "on"],
    ["--plot-title", "3", "T"],
    ["--plot-axis-title", "1", "q", "T"],
])
def test_build_plot_specs_errors(flags):
    with pytest.raises(SystemExit):
        pvrender.build_plot_specs(_plot_args(*flags), 2)


def test_build_plot_specs_log_on_positive_fixed_ok():
    args = _plot_args("--plot-range", "1", "x", "0.1", "1", "--plot-log", "1", "x", "on")
    assert pvrender.build_plot_specs(args, 1)[(1, "Bottom")]["log"] is True


def test_validate_cb_title_index():
    args = _plot_args("--cb-title", "1", "T")
    pvrender.validate_colorbar_args(args, 1)
    for bad in (["--cb-title", "0", "T"], ["--cb-title", "2", "T"], ["--cb-title", "a", "T"]):
        with pytest.raises(SystemExit):
            pvrender.validate_colorbar_args(_plot_args(*bad), 1)


def test_normalize_title():
    assert pvrender.normalize_title("") == ""
    assert pvrender.normalize_title(" ") == ""
    assert pvrender.normalize_title("   ") == ""
    assert pvrender.normalize_title(" A ") == " A "
    assert pvrender.normalize_title("Run A") == "Run A"
    args = _plot_args("--plot-title", "1", " ", "--plot-axis-title", "1", "y", "  ")
    assert args.plot_title == [(1, "")]
    assert pvrender.build_plot_specs(args, 1)[(1, "Left")]["title"] == ""


def test_enumerate_plots_filters_by_property():
    class V:
        def __init__(self, has):
            self.has = has
        def ListProperties(self):
            return ["LeftAxisUseCustomRange"] if self.has else ["Other"]
    a, b, c = V(True), V(False), V(True)
    assert pvrender.enumerate_plots([a, b, c]) == [a, c]


@pytestmark_pvbatch
@pytest.mark.integration
class TestPlots:

    def test_list_plots(self, outdir):
        r = _run("--list-plots", "--size", "320", outname=os.path.join(outdir, "o"))
        assert r.returncode == 0, r.stderr
        assert "XYChartView" in r.stdout and "QuartileChartView" in r.stdout

    def test_bad_plot_index_fails_before_colorbar_work(self, outdir):
        # Plot arguments are validated right after the colorbar arguments, before any
        # colorbar change (here an unknown colormap preset, which would fail when applied)
        # and before the per-frame colorbar precompute (--cb-data-range-clamp).
        r = _run("--cb-colormap", "1", "no such preset", "--cb-data-range-clamp", "1",
                 "--plot-range", "9", "y", "0", "1", "--si", "--size", "320",
                 outname=os.path.join(outdir, "o"))
        assert r.returncode != 0
        assert "error: --plot-range: plot index 9 out of range" in r.stderr, r.stderr
        assert "--cb-colormap" not in r.stderr, r.stderr
        assert "warning:" not in r.stderr, r.stderr
        assert "Traceback" not in r.stderr

    def test_plot_range_fixed_x_and_y(self, outdir):
        r, rep = _inspect("--plot-range", "1", "x", "-0.2", "0.3",
                          "--plot-range", "1", "y", "-2", "2", "--size", "320",
                          outname=os.path.join(outdir, "o"))
        assert r.returncode == 0, r.stderr
        axes = rep["plots"][0]["axes"]
        assert axes["Bottom"]["custom"] is True
        assert axes["Bottom"]["range"] == [-0.2, 0.3]
        assert axes["Left"]["custom"] is True
        assert axes["Left"]["range"] == [-2, 2]

    def test_plot_auto(self, outdir):
        r, rep = _inspect("--plot-range", "1", "y", "-2", "2", "--plot-auto", "1", "x",
                          "--size", "320", outname=os.path.join(outdir, "o"))
        assert r.returncode == 0, r.stderr
        assert rep["plots"][0]["axes"]["Bottom"]["custom"] is False
        assert rep["plots"][0]["axes"]["Left"]["custom"] is True

    def test_plot_log(self, outdir):
        r, rep = _inspect("--plot-log", "2", "x", "on", "--size", "320",
                          outname=os.path.join(outdir, "o"))
        assert r.returncode == 0, r.stderr
        assert rep["plots"][1]["axes"]["Bottom"]["log"] is True
        assert rep["plots"][0]["axes"]["Bottom"]["log"] is False

    def test_plot_titles(self, outdir):
        r, rep = _inspect("--plot-title", "1", "Run A", "--plot-axis-title", "1", "y", "w [m]",
                          "--size", "320", outname=os.path.join(outdir, "o"))
        assert r.returncode == 0, r.stderr
        assert rep["plots"][0]["title"] == "Run A"
        assert rep["plots"][0]["axes"]["Left"]["title"] == "w [m]"

    def test_plot_title_empty_clears(self, outdir):
        r, rep = _inspect("--plot-title", "1", " ", "--size", "320",
                          outname=os.path.join(outdir, "o"))
        assert r.returncode == 0, r.stderr
        assert rep["plots"][0]["title"] == ""

    def test_cb_title_blank_clears(self, outdir):
        r, rep = _inspect("--cb-title", "1", " ", "--size", "320",
                          outname=os.path.join(outdir, "o"))
        assert r.returncode == 0, r.stderr
        assert rep["colorbars"][0]["titles"] == [""]

    def test_cb_title(self, outdir):
        r, rep = _inspect("--cb-title", "1", "Displacement", "--size", "320",
                          outname=os.path.join(outdir, "o"))
        assert r.returncode == 0, r.stderr
        assert rep["colorbars"][0]["titles"] == ["Displacement"]

    def test_plot_index_out_of_range_fails(self, outdir):
        r = _run("--plot-range", "3", "y", "0", "1", "--size", "320",
                 outname=os.path.join(outdir, "o"))
        assert r.returncode != 0
        assert "plot" in (r.stderr + r.stdout).lower()


# ----------------------------------------------------------------
# Plot data ranges (all/grow/sym), margin, shared per-frame cue
# ----------------------------------------------------------------

def test_pad_range():
    assert pvrender.pad_range(0, 10) == pytest.approx((-0.5, 10.5))
    lo, hi = pvrender.pad_range(1, 100, log=True)
    assert lo == pytest.approx(10 ** -0.1) and hi == pytest.approx(10 ** 2.1)
    with pytest.raises(ValueError):
        pvrender.pad_range(0, 100, log=True)


def test_grow_entries():
    entries = [[0, -1, 1], [1, -0.5, 2], [2, -3, 0]]
    assert pvrender.grow_entries(entries) == [[0, -1, 1], [1, -1, 2], [2, -3, 2]]
    assert entries == [[0, -1, 1], [1, -0.5, 2], [2, -3, 0]]  # input unchanged
    assert pvrender.grow_entries([]) == []


def test_axis_series():
    # Series on the right axis belong to Right only, not to y/Left.
    visible, corners = ["a", "b"], ["b", "1"]
    assert pvrender.axis_series(visible, corners, "Left") == ["a"]
    assert pvrender.axis_series(visible, corners, "Right") == ["b"]
    assert pvrender.axis_series(visible, corners, "Bottom") == ["a", "b"]
    assert pvrender.axis_series(visible, corners, "Top") == []
    # corner 3 (top-left) plots on the left axis, corner 2 (top-right) on the right axis
    assert pvrender.axis_series(["a", "b", "c"], ["a", "3", "b", "2"], "Left") == ["a", "c"]
    assert pvrender.axis_series(["a", "b", "c"], ["a", "3", "b", "2"], "Right") == ["b"]
    # corners 0 and 1 plot on the bottom axis, corners 2 and 3 on the top axis
    assert pvrender.axis_series(["a", "b", "c"], ["a", "3", "b", "2"], "Bottom") == ["c"]
    assert pvrender.axis_series(["a", "b", "c"], ["a", "3", "b", "2"], "Top") == ["a", "b"]


def test_split_series_name():
    arrays = ["z-Displacement [m]", "Points", "U"]
    split = pvrender.split_series_name
    assert split("z-Displacement [m] (stats)", arrays) == ("z-Displacement [m]", -1)
    assert split("z-Displacement [m] (id=0)", arrays) == ("z-Displacement [m]", -1)
    assert split("z-Displacement [m]", arrays) == ("z-Displacement [m]", -1)
    assert split("U_X", arrays) == ("U", 0)
    assert split("U_Y", arrays) == ("U", 1)
    assert split("U_Z", arrays) == ("U", 2)
    assert split("U_Magnitude", arrays) == ("U", -1)
    assert split("U_2", arrays) == ("U", 2)
    assert split("Points_X", arrays) == ("Points", 0)
    assert split("U_X (id=12)", arrays) == ("U", 0)
    assert split("nope", arrays) is None
    assert split("U_W", arrays) is None
    assert split("V_X", arrays) is None


def test_split_block_suffix():
    split = pvrender.split_block_suffix
    assert split("z-Displacement [m] (id=0)") == ("z-Displacement [m]", "id=0")
    assert split("z-Displacement [m] (stats)") == ("z-Displacement [m]", "stats")
    assert split("N (vtkMultiBlockDataSet)") == ("N", "vtkMultiBlockDataSet")
    assert split("Point Coordinates_X (id=12)") == ("Point Coordinates_X", "id=12")
    assert split("p (bar) (block 1)") == ("p (bar)", "block 1")
    assert split("z-Displacement [m]") == ("z-Displacement [m]", None)
    assert split("min(z-Displacement [m])") == ("min(z-Displacement [m])", None)
    assert split("U_X") == ("U_X", None)


@pytest.mark.parametrize("properties, expected", [
    ({"BlockSelectors": ["/Root/id0"]}, ["/Root/id0"]),
    ({"BlockSelectors": []}, []),
    ({"CompositeDataSetIndex": [1, 3]}, ["//*[@cid='1']", "//*[@cid='3']"]),   # ParaView 6.0
    ({"CompositeDataSetIndex": 2}, ["//*[@cid='2']"]),   # a single value, e.g. of histograms
    ({}, []),
])
def test_block_selectors(properties, expected):
    rep = SimpleNamespace(ListProperties=lambda: list(properties),
                          GetPropertyValue=properties.__getitem__)
    assert pvrender.block_selectors(rep) == expected


def test_finish_plot_range():
    finish = pvrender.finish_plot_range
    r, note = finish(-1, 3, False, False)
    assert r == pytest.approx((-1.2, 3.2)) and note is None
    r, note = finish(-1, 3, True, False)  # sym first, then the margin
    assert r == pytest.approx((-3.3, 3.3)) and note is None
    # On a log axis a lower bound <= 0 is clipped to hi / 1000
    r, note = finish(-1, 100, False, True)
    assert note == "clipped"
    assert r == pytest.approx(pvrender.pad_range(0.1, 100, log=True))
    assert finish(-5, 0, False, True) == (None, "nonpositive")
    assert finish(2, 2, False, False) == (None, "degenerate")


def _right_axis_state(fixtures):
    return os.path.join(fixtures, "right_axis_state.pvsm")


@pytestmark_pvbatch
@pytest.mark.integration
class TestPlotRanges:
    """--plot-data-range-all/grow and --plot-sym on the main state's Line Chart (plot 1,
    PlotOverLine over x = -0.5 .. 0.5) and Plot Data Over Time (plot 2, time 0 .. 10)."""

    def test_plot_all_y_line_chart(self, outdir):
        r, rep = _inspect("--plot-data-range-all", "1", "y", "--size", "320",
                          outname=os.path.join(outdir, "all"))
        assert r.returncode == 0, r.stderr
        left = rep["plots"][0]["axes"]["Left"]
        assert left["custom"] is True
        lo, hi = left["range"]
        assert lo < 0 < hi
        r, rep = _inspect("--plot-data-range-grow", "1", "y", "--sa", "--animation-format", "png",
                          "--size", "160", outname=os.path.join(outdir, "grow"))
        assert r.returncode == 0, r.stderr
        glo, ghi = rep["plots"][0]["axes"]["Left"]["range"]
        assert rep["plots"][0]["axes"]["Left"]["custom"] is True
        assert lo <= glo + 1e-9 and ghi <= hi + 1e-9
        # grow ends at the union over all frames, which is the 'all' range
        assert glo == pytest.approx(lo, abs=1e-9) and ghi == pytest.approx(hi, abs=1e-9)

    def test_plot_all_x_line_chart(self, outdir):
        r, rep = _inspect("--plot-data-range-all", "1", "x", "--size", "320",
                          outname=os.path.join(outdir, "o"))
        assert r.returncode == 0, r.stderr
        bottom = rep["plots"][0]["axes"]["Bottom"]
        assert bottom["custom"] is True
        assert bottom["range"] == pytest.approx([-0.55, 0.55], abs=1e-6)

    def test_plot_all_x_quartile_time(self, outdir):
        r, rep = _inspect("--plot-data-range-all", "2", "x", "--size", "320",
                          outname=os.path.join(outdir, "o"))
        assert r.returncode == 0, r.stderr
        bottom = rep["plots"][1]["axes"]["Bottom"]
        assert bottom["custom"] is True
        assert bottom["range"] == pytest.approx([-0.5, 10.5], abs=1e-6)

    def test_plot_sym(self, outdir):
        r, rep = _inspect("--plot-data-range-all", "1", "y", "--plot-sym", "1", "y",
                          "--size", "320", outname=os.path.join(outdir, "o"))
        assert r.returncode == 0, r.stderr
        left = rep["plots"][0]["axes"]["Left"]
        assert left["custom"] is True
        lo, hi = left["range"]
        assert hi > 1  # data max ~1 plus the 5 % margin (the state's range is [-1, 1])
        assert lo == pytest.approx(-hi, abs=1e-12)

    def test_plot_all_quartile(self, outdir):
        r, rep = _inspect("--plot-data-range-all", "2", "y", "--size", "320",
                          outname=os.path.join(outdir, "o"))
        assert r.returncode == 0, r.stderr
        left = rep["plots"][1]["axes"]["Left"]
        assert left["custom"] is True
        lo, hi = left["range"]
        assert lo < 0 < hi

    def test_plot_grow_animation(self, outdir):
        out = os.path.join(outdir, "o")
        r, rep = _inspect("--plot-data-range-grow", "1", "y", "--sa", "--animation-format",
                          "png", "--frame-end", "3", "--size", "160", outname=out)
        assert r.returncode == 0, r.stderr
        assert rep["plots"][0]["axes"]["Left"]["custom"] is True
        lo, hi = rep["plots"][0]["axes"]["Left"]["range"]
        assert lo < 0 < hi

    def test_plot_grow_and_cb_grow_share_cue(self, outdir):
        # one cue carries both colorbar and plot ranges
        r, rep = _inspect("--plot-data-range-grow", "2", "y", "--cb-data-range-grow", "1",
                          "--sa", "--animation-format", "png", "--frame-end", "2",
                          "--size", "160", outname=os.path.join(outdir, "o"))
        assert r.returncode == 0, r.stderr
        assert rep["plots"][1]["axes"]["Left"]["custom"] is True
        lo, hi = rep["colorbars"][0]["range"]
        assert lo < hi

    def test_plot_grow_image(self, outdir):
        out = os.path.join(outdir, "o")
        r, rep = _inspect("--plot-data-range-grow", "1", "x", "--si", "--size", "160",
                          outname=out)
        assert r.returncode == 0, r.stderr
        assert os.path.isfile(out + ".png")
        bottom = rep["plots"][0]["axes"]["Bottom"]
        assert bottom["custom"] is True
        assert bottom["range"] == pytest.approx([-0.55, 0.55], abs=1e-6)

    def test_plot_right_axis_separate(self, outdir, fixtures):
        # arc_length is on the right axis; y/Left uses z-Displacement only.
        r, rep = _inspect("--plot-data-range-all", "1", "y", "--plot-data-range-all", "1", "right",
                          "--size", "320", outname=os.path.join(outdir, "o"),
                          state=_right_axis_state(fixtures), datadir=None)
        assert r.returncode == 0, r.stderr
        axes = rep["plots"][0]["axes"]
        assert axes["Left"]["custom"] is True and axes["Right"]["custom"] is True
        llo, lhi = axes["Left"]["range"]
        rlo, rhi = axes["Right"]["range"]
        # arc_length runs 0 .. sqrt(2) along the diagonal line
        assert rlo <= 0 and rhi >= math.sqrt(2) - 1e-6
        assert llo < 0 < lhi
        assert lhi < rhi

    def test_plot_all_log_clips_and_warns(self, outdir):
        # x runs -0.5 .. 0.5: on a log axis the lower bound is clipped to 0.5 / 1000
        r, rep = _inspect("--plot-data-range-all", "1", "x", "--plot-log", "1", "x", "on",
                          "--size", "320", outname=os.path.join(outdir, "o"))
        assert r.returncode == 0, r.stderr
        assert "clipped" in r.stderr
        bottom = rep["plots"][0]["axes"]["Bottom"]
        assert bottom["custom"] is True and bottom["log"] is True
        assert bottom["range"] == pytest.approx(list(pvrender.pad_range(0.0005, 0.5, log=True)),
                                                rel=1e-6)

    def test_plot_all_quartile_stats_block(self, outdir, fixtures):
        # Plot Data Over Time statistics: the range is min(z) .. max(z) over all points
        # and times, i.e. the global data range (-0.99987 .. 1.0), plus the 5 % margin.
        r, rep = _inspect("--plot-data-range-all", "1", "y", "--size", "320",
                          outname=os.path.join(outdir, "o"),
                          state=os.path.join(fixtures, "stats_chart_state.pvsm"))
        assert r.returncode == 0, r.stderr
        assert "not found" not in r.stderr
        left = rep["plots"][0]["axes"]["Left"]
        assert left["custom"] is True
        assert left["range"] == pytest.approx(list(pvrender.pad_range(-0.99987, 1.0)), abs=1e-4)

    def test_plot_all_quartile_stale_stats_series_silent(self, outdir):
        # The main state's Plot Data Over Time shows block id=0 and keeps a stale visible
        # '(stats)' series (statistics are off, so no stats block exists): no warning, and
        # the range is exactly block id=0's range (-0.99413 .. 1.0) plus the margin.
        r, rep = _inspect("--plot-data-range-all", "2", "y", "--size", "320",
                          outname=os.path.join(outdir, "o"))
        assert r.returncode == 0, r.stderr
        assert "warning" not in r.stderr, r.stderr
        left = rep["plots"][1]["axes"]["Left"]
        assert left["custom"] is True
        assert left["range"] == pytest.approx(list(pvrender.pad_range(-0.99412966, 1.0)),
                                              abs=1e-6)

    # blocks_chart_state: block id=0 (corner point) spans -0.858216 .. 0.994743, block id=1
    # (center) -0.994130 .. 1.0; the union would be -0.994130 .. 1.0.
    ID0 = (-0.8582162261009216, 0.9947432279586792)

    def test_plot_hidden_block_series_excluded(self, outdir, fixtures):
        # plot 1 selects both blocks but shows only the id=0 series; plot 2 selects only
        # block id=0, so its visible '(id=1)' series draws nothing.
        r, rep = _inspect("--plot-data-range-all", "1", "y", "--plot-data-range-all", "2", "y",
                          "--plot-data-range-all", "1", "x", "--size", "320",
                          outname=os.path.join(outdir, "o"),
                          state=os.path.join(fixtures, "blocks_chart_state.pvsm"))
        assert r.returncode == 0, r.stderr
        assert "warning" not in r.stderr, r.stderr
        expected = list(pvrender.pad_range(*self.ID0))
        for plot in rep["plots"]:
            assert plot["axes"]["Left"]["custom"] is True
            assert plot["axes"]["Left"]["range"] == pytest.approx(expected, abs=1e-6)
        assert rep["plots"][0]["axes"]["Bottom"]["range"] == pytest.approx([-0.5, 10.5],
                                                                           abs=1e-6)

    def test_plot_no_visible_series_warns(self, outdir, fixtures):
        r, rep = _inspect("--plot-data-range-all", "1", "top", "--size", "320",
                          outname=os.path.join(outdir, "o"),
                          state=_right_axis_state(fixtures), datadir=None)
        assert r.returncode == 0, r.stderr
        assert "warning:" in r.stderr and "Top" in r.stderr
        assert rep["plots"][0]["axes"]["Top"]["custom"] is False


@pytestmark_pvbatch
@pytest.mark.integration
class TestChartsDrawSavedSeries:
    """Charts draw the series the saved state shows (n_plotted counts the series the VTK
    chart actually plots)."""

    def test_quartile_chart_draws_saved_series(self, outdir):
        # Plot Data Over Time shows 'z-Displacement [m] (id=0)' of the selected block /Root/id0
        r, rep = _inspect("--si", "--time", "1", "--size", "320",
                          outname=os.path.join(outdir, "o"))
        assert r.returncode == 0, r.stderr
        assert rep["plots"][1]["type"] == "QuartileChartView"
        assert rep["plots"][1]["n_plotted"] >= 1

    def test_line_chart_draws_saved_series(self, outdir):
        r, rep = _inspect("--si", "--time", "1", "--size", "320",
                          outname=os.path.join(outdir, "o"))
        assert r.returncode == 0, r.stderr
        assert rep["plots"][0]["type"] == "XYChartView"
        assert rep["plots"][0]["n_plotted"] >= 1


# ----------------------------------------------------------------
# --font-scale
# ----------------------------------------------------------------

class TestFontScale:

    @pytest.mark.parametrize("size, factor, expected", [
        (16, 2.0, 32),
        (16, 0.5, 8),
        (14, 1.25, 18),    # 17.5 rounds half up
        (12, 1.125, 14),   # 13.5 rounds half up
        (18, 1.0, 18),
        (3, 0.1, 1),       # never below 1
    ])
    def test_scale_font_size(self, size, factor, expected):
        assert pvrender.scale_font_size(size, factor) == expected

    def test_default_is_none(self):
        assert pvrender.parse_args(["x.pvsm"]).font_scale is None

    def test_parses_float(self):
        assert pvrender.parse_args(["x.pvsm", "--font-scale", "1.5"]).font_scale == 1.5

    @pytest.mark.parametrize("value", ["0", "-1", "inf", "nan"])
    def test_non_positive_parse_error(self, value):
        with pytest.raises(SystemExit):
            pvrender.parse_args(["x.pvsm", "--font-scale", value])


@pytestmark_pvbatch
@pytest.mark.integration
class TestFontScaleIntegration:

    # One font size from each kind of proxy in the test state (key: view/proxy.property)
    EXPECTED_KEYS = [
        "RenderView/ScalarBarWidgetRepresentation.TitleFontSize",
        "RenderView/ScalarBarWidgetRepresentation.LabelFontSize",
        "RenderView/TextSourceRepresentation.FontSize",
        "RenderView/GridAxes3DActor.XTitleFontSize",
        "RenderView/GridAxesRepresentation.XLabelFontSize",
        "XYChartView/XYChartView.ChartTitleFontSize",
        "XYChartView/XYChartView.LeftAxisLabelFontSize",
        "XYChartView/XYChartView.LegendFontSize",
    ]

    def test_font_scale_doubles_every_font_size(self, outdir):
        r, base = _inspect("--si", "--time", "1", "--size", "320",
                           outname=os.path.join(outdir, "base"))
        assert r.returncode == 0, r.stderr
        r, big = _inspect("--si", "--time", "1", "--size", "320", "--font-scale", "2",
                          outname=os.path.join(outdir, "big"))
        assert r.returncode == 0, r.stderr
        for key in self.EXPECTED_KEYS:
            assert key in base["fonts"], sorted(base["fonts"])
        assert base["fonts"].keys() == big["fonts"].keys()
        for key, sizes in base["fonts"].items():
            assert big["fonts"][key] == [2 * s for s in sizes], key
        assert os.path.isfile(os.path.join(outdir, "big.png"))

    def test_font_scale_creates_no_representations(self, outdir):
        r, rep = _inspect("--si", "--time", "1", "--size", "320", "--font-scale", "2",
                          outname=os.path.join(outdir, "out"))
        assert r.returncode == 0, r.stderr
        assert (rep["cameras"][0]["visible_sources"]
                == TestNoStrayRepresentations.STATE_VISIBLE)


# ----------------------------------------------------------------
# Python scripts as input
# ----------------------------------------------------------------

@pytest.mark.parametrize("path, files, expected", [
    ("C:/old/run/a.pvd", ["a.pvd", "run/a.pvd"], "a.pvd"),
    ("C:\\old\\run\\a.pvd", ["run/a.pvd", "old/run/a.pvd"], "run/a.pvd"),
    ("/old/run/a.pvd", ["old/run/a.pvd"], "old/run/a.pvd"),
    ("/old/run/a.pvd", ["other/a.pvd"], None)])
def test_locate_in_datadir(tmp_path, path, files, expected):
    for name in files:
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).touch()
    found = pvrender.locate_in_datadir(path, str(tmp_path))
    assert found == (expected and abspath(tmp_path / expected))


@pytestmark_pvbatch
@pytest.mark.integration
class TestPythonState:
    """A .py input gives what the .pvsm it was exported from gives."""

    def _moved_state(self, outdir, fixtures):
        """The exported radial wave state, with its data in a folder that doesn't exist."""
        with open(os.path.join(fixtures, "radial_wave_state.py"), encoding="utf-8") as f:
            script = f.read()
        data = DATA.replace("\\", "/")
        assert script.count(data) == 2
        path = os.path.join(outdir, "moved.py")
        with open(path, "w", encoding="utf-8") as f:
            f.write(script.replace(data, "C:/nonexisting/data"))
        return path

    def test_same_as_pvsm(self, outdir, fixtures):
        flags = ["--si", "--time", "5", "--size", "320", "--fit-camera", "fit",
                 "--font-scale", "1.5", "--cb-data-range-all", "1",
                 "--plot-data-range-all", "1", "y", "--plot-data-range-grow", "2", "y"]
        r, expected = _inspect(*flags, outname=os.path.join(outdir, "pvsm"))
        assert r.returncode == 0, r.stderr
        r, rep = _inspect(*flags, outname=os.path.join(outdir, "py"),
                          state=self._moved_state(outdir, fixtures))
        assert r.returncode == 0, r.stderr
        for report in (rep, expected):
            # The Min/Max text of the colorbar, at --time (not the range over all times)
            assert report["colorbars"][0]["data_ranges"] == [
                pytest.approx([-0.999764, 0.999912], abs=1e-5)]
            # Exported states lack the hidden representations: compare the sizes, not how many
            report["fonts"] = {name: set(sizes) for name, sizes in report["fonts"].items()}
        assert rep == expected

    def test_block_selection_same_as_pvsm(self, outdir, fixtures):
        reports = []
        for ext in ("pvsm", "py"):
            r, rep = _inspect("--si", "--size", "320", outname=os.path.join(outdir, ext),
                              state=os.path.join(fixtures, "blocks_chart_state." + ext))
            assert r.returncode == 0, r.stderr
            reports.append(rep)
        assert reports[0] == reports[1]

    def test_filenames(self, outdir, fixtures):
        files = {n: os.path.join(DATA, n) for n in ("radial_wave.pvd", "probe_points.csv")}
        r, rep = _inspect("-f", repr(files), "--si", "--size", "320",
                          outname=os.path.join(outdir, "out"),
                          state=self._moved_state(outdir, fixtures), datadir=None)
        assert r.returncode == 0, r.stderr
        assert len(rep["timesteps"]) == 21

    def test_fallback_outside_datadir_fails(self, outdir, fixtures):
        # The template run's CSV still exists, so the script itself runs without an error
        r, _ = _inspect("--si", "--size", "320", outname=os.path.join(outdir, "out"),
                        state=os.path.join(fixtures, "radial_wave_state.py"),
                        datadir=os.path.join(fixtures, "data_partial"))
        assert r.returncode != 0
        assert "outside --datadir" in r.stderr and "probe_points.csv" in r.stderr

    def test_failing_script(self, outdir, fixtures):
        r, _ = _inspect("--si", "--size", "320", outname=os.path.join(outdir, "out"),
                        state=self._moved_state(outdir, fixtures), datadir=None)
        assert r.returncode != 0
        assert "error:" in r.stderr and "--datadir" in r.stderr

    def test_script_without_compatibility_version(self, outdir):
        # Runs with the defaults of the installed version, as in pvpython
        script = os.path.join(outdir, "scene.py")
        with open(script, "w", encoding="utf-8") as f:
            f.write("""import paraview
from paraview.simple import *
print("compatibility:", paraview.compatibility.major, paraview.compatibility.minor)
Show(Sphere(), CreateRenderView())
""")
        r, _ = _inspect("--list-readers", outname=os.path.join(outdir, "out"), state=script,
                        datadir=None)
        assert r.returncode == 0, r.stderr
        assert "compatibility: None None" in r.stdout

    def test_handwritten_script(self, outdir):
        # No layout, no camera, an old compatibility version, own output and exit
        script, stray = os.path.join(outdir, "scene.py"), os.path.join(outdir, "stray.png")
        with open(script, "w", encoding="utf-8") as f:
            f.write(f"""import sys
import paraview
paraview.compatibility.major = 5
paraview.compatibility.minor = 11
from paraview.simple import *

def main():
    view = CreateRenderView()
    Show(Sphere(Radius=50), view)
    Render()
    SaveScreenshot({stray!r}, view)
    sys.exit(0)

if __name__ == "__main__":
    main()
""")
        out = os.path.join(outdir, "out")
        r, rep = _inspect("--si", "--size", "320", outname=out, state=script, datadir=None)
        assert r.returncode == 0, r.stderr
        assert "warning:" in r.stderr and "SaveScreenshot" in r.stderr
        assert os.path.isfile(out + ".png") and not os.path.exists(stray)
        assert rep["cameras"][0]["position"][2] > 100   # reset to the sphere by Render()
