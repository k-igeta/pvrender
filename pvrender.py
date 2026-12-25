r"""
pvrender.py - render ParaView state files from the command line

Loads a ParaView state file (.pvsm) or a ParaView Python script (.py), optionally with other data
files, and saves screenshots, animations, extracts or a new state file. Requires only ParaView 6.0
or newer. `python pvrender.py --help` prints this manual.

USAGE

    pvbatch  pvrender.py <statefile.pvsm|script.py> [options]
    pvpython pvrender.py <statefile.pvsm|script.py> [options]

Use pvbatch for rendering offscreen (requires no display). Use pvpython only for --interact.
Both are in the bin directory of the ParaView installation.

CONVENTIONS

- Files are saved only with an output option (--si, --sa, --se, --ss). The --list-* options do not
  end the run. All of them, including --list-colormaps, require a state file.
- Errors are reported on stderr and end the run with a non-zero exit code. Warnings
  ("warning: ...") are reported on stderr and do not change the exit code.
- Output files for -o NAME: NAME.png (--si), NAME.mp4 (--sa), NAME.0000.png, NAME.0001.png, ...
  (--sa with an image format, numbered by frame), NAME_extracts/ (--se), NAME.pvsm (--ss).
  Existing files are overwritten, except the loaded state file. Missing directories are created.
- The --list-* options print the indices of layouts, views, colorbars and plots, starting at 1.
  Frame numbers start at 0.
- Colorbars and plots are numbered within the rendered views. Specify the same --layout and --view
  with --list-* as for rendering.
- "All frames" are the frames selected by the --frame-* options, also without --sa. Default: every
  frame of the animation (in the mode "Snap To TimeSteps": every data time step). For a screenshot
  at a --time that is not one of these frames, this time is included.
- Repeatable options are specified once per item: --cb-range 1 0 5 --cb-range 2 0 9
- Options with a list of values end at the next option; specify the state file first.
- Enclose names and titles in double quotes, valid in bash, cmd and PowerShell. The examples use
  the line continuation \ of bash; the equivalent is ^ in cmd and a backtick in PowerShell.

OPTIONS

Data files

    -d, --datadir DIR          Load the data files from DIR, matched by file name.
    --restrict-to-datadir      Python scripts: error if any reader file is not found in
                               --datadir. No effect on .pvsm files (ParaView 6.2).
    -f, --filenames DICT       Map readers (see --list-readers) to files. Not with --datadir:
                               "{'reader.pvd': '/path/to/file.pvd'}"
    --keep-path READER         Allow this reader to read a file outside --datadir, e.g. shared
                               reference data. The file must exist. Repeatable.
    --allow-missing-data       Warning instead of error for data files missing or outside --datadir.
    --list-readers             Print the readers: index, name, used in the rendered views, paths.

Outputs

    --save-image, --si         Save a screenshot.
    --save-animation, --sa     Save an animation.
    --save-extracts, --se      Save the extracts configured in the state.
    --save-state, --ss         Save a .pvsm with the selected layout, the current data paths and
                               the applied options, except per-frame ranges.
    -i, --interact             Open the rendered views before saving, one at a time; q continues.
    -o, --outputname NAME      Output path without extension (default: rendered).
    --suffix                   Append the local date and time to NAME: _YYYYMMDD_HHMMSS.

Layout, view and time

    --layout INDEX|NAME        Layout to render (default: 1).
    --view INDEX               View of the layout to render (default: 0, all views).
    --time T                   Time of --save-image, --interact and --save-state (default:
                               end time of the animation, not the time saved in the state).
    --interp-interval DT       Set the Discrete Time Step Interval of all Temporal
                               Interpolators, for evenly spaced time steps. 0: original steps.
                               The --frame-* options refer to the new steps.
    --list-layouts             Print the layouts: index, name, size.
    --list-views               Print the views of the layout: index, type, size.

Size and style

    --size N | W H             Layout size in pixels: longest side (preserves the aspect ratio)
                               or width and height (default: 1920). A single --view has its
                               share of the layout size. Text has a fixed size in pixels and
                               occupies a larger fraction of a smaller image.
    --image-resolution N | W H Resolution of screenshots and animations, if different from the
                               size of the layout or view. The relative text size is preserved
                               only at integer multiples of that size; otherwise text is larger.
                               Axes grid labels are not scaled.
    --font-scale F             Multiply all font sizes in the rendered views by F > 0, in
                               addition to the scaling with --image-resolution.
    --no-font-scaling          Do not scale fonts with --image-resolution.
    --palette NAME             Color palette (background and foreground colors): gray (default),
                               darkgray, neutralgray, lightgray, white, black, gradient.
    --output-palette NAME      Color palette of screenshots and animations, if other than --palette.
    --transparent-background   Transparent screenshot background, for formats that support it.

Camera

    --fit-camera fit|out       Fit the camera of each Render View to the bounds of the visible
                               data. The view direction is preserved.
                               fit: center on the bounds and fill the view up to the margin.
                               out: move out only if the bounds do not fit within the margin.
    --fit-margin PCT           Margin per side in percent of the view, 0 <= PCT < 50 (default: 5).

Screenshots and animations

    --image-format FMT         png (default), jpg, jpeg, bmp, tif, tiff, vtk.
    --animation-format FMT     Video: mp4 (default), avi, ogv.
                               Image sequence: png, jpg, jpeg, tif, tiff.
    --framerate N              Frames per second (default: 30).
    --frame-start N            First frame (default: 0).
    --frame-end N              Last frame, inclusive (default: -1, the last one).
    --frame-stride N           Step between frames (default: 1).
    --bitrate N                Video bitrate in bits per second (default: 0, estimated).
    --motion-factor F          Bits per pixel and frame for the bitrate estimate, from 0.05 for
                               low motion to 0.2 for high motion (default: 0.1).

    The --frame-* options and --framerate also apply to --save-extracts.

Colorbars (N: index from --list-colorbars)

    --cb-range N MIN MAX       Fixed range. Repeatable.
    --cb-data-range-all N ...  Data range over all time steps, regardless of --frame-*.
    --cb-data-range-clamp N ...
                               Per frame: data range of the frame.
    --cb-data-range-grow N ... Per frame: data range from first to current frame.
    --cb-sym N ...             Make a data range symmetric around zero: [-A, A] with
                               A = max(|min|, |max|).
    --cb-share N N ...         Set these colorbars to the union of their --cb-data-range-all
                               ranges. Repeatable.
    --cb-colormap N NAME       Colormap preset, case-insensitive. The ending " (matplotlib)" of
                               some presets in ParaView 6.0 is optional. Repeatable.
    --cb-discretize N STEPS    Divide the colormap into STEPS >= 2 uniform bands. Repeatable.
    --cb-title N TEXT          Title; " " clears it. Repeatable.
    --list-colorbars           Print the colorbars: index, array, association, current range.
    --list-colormaps           Print the names of all colormap presets.

Plots (N: index from --list-plots; AXIS: x or bottom, y or left, right, top)

    --plot-range N AXIS MIN MAX
                               Fixed axis range. Repeatable.
    --plot-data-range-all N AXIS
                               Data range over all frames. Repeatable.
    --plot-data-range-grow N AXIS
                               Per frame: data range from first to current frame. Repeatable.
    --plot-auto N AXIS         Automatic range; disables a custom range in the state. Repeatable.
    --plot-sym N AXIS          Make a data range symmetric around zero. Repeatable.
    --plot-log N AXIS on|off   Logarithmic axis. Repeatable.
    --plot-title N TEXT        Plot title; " " clears it. Repeatable.
    --plot-axis-title N AXIS TEXT
                               Axis title; " " clears it. Repeatable.
    --list-plots               Print the plots: index, type, title, axis settings.

NOTES

Data files
- A state contains absolute data paths. For a file that is not found in --datadir, ParaView
  retains the original path, which can refer to the data of another run. This is an error, as are
  missing files, including those listed in a .pvd. --keep-path exempts a reader from the
  --datadir check.
- Only readers used in the rendered views are checked. Readers not in --filenames keep their paths.

Python scripts as input
- The script is executed without sandboxing. Its SaveScreenshot, SaveAnimation, SaveExtracts,
  SaveState and Interact calls are skipped with a warning.
- --datadir and --filenames replace file names passed to the constructor of a reader, e.g.
  PVDReader(registrationName='a.pvd', FileName='...'), not those assigned later. --datadir
  also applies to OpenDataFile.
- sys.argv contains the arguments of pvrender. The script directory is not added to sys.path.
- A script that does not configure the animation must call
  GetAnimationScene().UpdateAnimationUsingDataTimeSteps() to animate the data time steps.

Camera
- --fit-camera uses the bounds over all frames; the camera is constant during an animation. To fit
  a screenshot to one frame, use e.g. --frame-start 7 --frame-end 7 and the --time of that frame.
- The bounds exclude colorbars, axes grids and text. Increase --fit-margin to reserve space for
  them; recommended: 10 to 20.
- Translation, Scale and Orientation of a representation are ignored, with a warning.

Colorbar ranges
- Each colorbar accepts one range option: --cb-range or one of --cb-data-range-*.
- Data ranges are those of the component or magnitude that the colorbar shows.
- --cb-sym requires a --cb-data-range-* option for the same colorbar. With --cb-share, it is
  applied after the union and must be specified for all colorbars of the group or none.
- Point data and cell data arrays with the same name are separate colorbars, but by default share
  one colormap and thus one range (marked by --list-colorbars). If different ranges are specified,
  a warning identifies the colorbar whose range is ignored.

Plot ranges
- Each axis accepts one of --plot-range, --plot-data-range-all, --plot-data-range-grow and
  --plot-auto. --plot-sym requires one of the two data range options for the same axis.
- Data ranges cover the visible series on the axis, plus a margin of 5 % on each side.
- On a logarithmic axis, --plot-range requires MIN > 0, and a data range with min <= 0 < max starts
  at max / 1000, with a warning.

Comparison of runs
- Data ranges and --fit-camera depend on the data of each run. For images with identical ranges
  and camera, use --cb-range, --plot-range and the camera of the state.

EXAMPLES

Contents of a state file

    # Layouts, views and readers
    pvbatch pvrender.py scene.pvsm --list-layouts --list-views --list-readers

    # Colorbars and plots of view 2, then a fixed range for colorbar 1 of that view
    pvbatch pvrender.py scene.pvsm --view 2 --list-colorbars --list-plots
    pvbatch pvrender.py scene.pvsm --view 2 --cb-range 1 0 500 --si

    # Colorbars and plots if the data files are not available
    pvbatch pvrender.py scene.pvsm --list-colorbars --list-plots --allow-missing-data

Screenshots

    # End time, saved as rendered.png
    pvbatch pvrender.py scene.pvsm --si

    # Specified time, exact size, JPEG
    pvbatch pvrender.py scene.pvsm --si --time 5.0 --size 1920 1080 --image-format jpg

    # View 2 of the layout
    pvbatch pvrender.py scene.pvsm --si --view 2

    # Layout selected by name
    pvbatch pvrender.py scene.pvsm --si --layout "Layout #2"

    # Publication figure: twice the layout size, white background, larger text
    pvbatch pvrender.py scene.pvsm --si --size 1600 1200 --image-resolution 3200 2400 \
        --palette white --font-scale 1.3 -o figures/stress

    # Transparent background, date and time in the file name
    pvbatch pvrender.py scene.pvsm --si --transparent-background --suffix

Other data files

    # Data of another run
    pvbatch pvrender.py scene.pvsm -d runs/run_002 --si -o out/run_002

    # Shared reference file outside the run directory
    pvbatch pvrender.py scene.pvsm -d runs/run_002 --keep-path reference.csv --si

    # Individual readers mapped to files
    pvbatch pvrender.py scene.pvsm -f "{'result.pvd': 'runs/run_003/result.pvd'}" --si

    # State file with the new data paths, for the ParaView GUI
    pvbatch pvrender.py scene.pvsm -d runs/run_002 --ss -o run_002

    # Python state file as input; --ss converts it to .pvsm
    pvbatch pvrender.py scene.py -d runs/run_002 --si --ss -o out/run_002

Parameter study

    # Ranges and camera fitted to the data of each run
    pvbatch pvrender.py scene.pvsm -d runs/run_042 --si -o out/run_042 --fit-camera fit \
        --cb-data-range-all 1 --cb-title 1 "Displacement [m]" \
        --plot-data-range-all 1 y --plot-title 1 "Displacement, run 042"

    # Identical ranges and camera for all runs, for direct comparison
    pvbatch pvrender.py scene.pvsm -d runs/run_042 --si -o out/run_042 \
        --cb-range 1 0 0.5 --plot-range 1 x 0 10 --plot-range 1 y -0.5 0.5

Animations

    # MP4 of all frames at 10 frames per second
    pvbatch pvrender.py scene.pvsm --sa --framerate 10

    # Every second frame from 10 to 50
    pvbatch pvrender.py scene.pvsm --sa --frame-start 10 --frame-end 50 --frame-stride 2

    # PNG sequence
    pvbatch pvrender.py scene.pvsm --sa --animation-format png -o frames/scene

    # First 6 frames
    pvbatch pvrender.py scene.pvsm --sa --frame-end 5 -o out/preview

    # Time steps of 0.04 s, played in real time; the state must contain a Temporal Interpolator
    pvbatch pvrender.py scene.pvsm --sa --interp-interval 0.04 --framerate 25

    # Screenshot and animation in one run
    pvbatch pvrender.py scene.pvsm --si --sa -o out/scene

Camera

    # Fit to the data, with a margin for a colorbar
    pvbatch pvrender.py scene.pvsm --si --fit-camera fit --fit-margin 15

    # Camera of the state, moved out only if the data does not fit
    pvbatch pvrender.py scene.pvsm -d runs/run_005 --si --fit-camera out

Colorbars

    # Fixed range
    pvbatch pvrender.py scene.pvsm --si --cb-range 1 0 500

    # Data range over all time steps, symmetric around zero, diverging colormap
    pvbatch pvrender.py scene.pvsm --sa --cb-data-range-all 1 --cb-sym 1 \
        --cb-colormap 1 "Cool to Warm"

    # Data range of each frame
    pvbatch pvrender.py scene.pvsm --sa --cb-data-range-clamp 1

    # Data range from the first to the current frame, for two colorbars
    pvbatch pvrender.py scene.pvsm --sa --cb-data-range-grow 1 2

    # Common symmetric range for two colorbars, e.g. maximum and minimum principal stress
    pvbatch pvrender.py scene.pvsm --si --cb-data-range-all 1 2 --cb-share 1 2 --cb-sym 1 2

    # Viridis with 10 bands and a new title
    pvbatch pvrender.py scene.pvsm --si --cb-colormap 1 Viridis --cb-discretize 1 10 \
        --cb-title 1 "Temperature [K]"

Plots

    # Fixed y axis range and titles
    pvbatch pvrender.py scene.pvsm --si --plot-range 1 y -2 2 --plot-title 1 "Probe A" \
        --plot-axis-title 1 x "Time [s]" --plot-axis-title 1 y "Displacement [m]"

    # y axis range from the data of all frames, symmetric around zero
    pvbatch pvrender.py scene.pvsm --sa --plot-data-range-all 1 y --plot-sym 1 y

    # Logarithmic x axis from 0.01 to 100, automatic y axis range
    pvbatch pvrender.py scene.pvsm --si --plot-log 1 x on --plot-range 1 x 0.01 100 \
        --plot-auto 1 y

Extracts and interaction

    # Extracts configured in the state, for the first 11 frames
    pvbatch pvrender.py scene.pvsm --se --frame-end 10 -o out/scene

    # Screenshot after interactive adjustment of the camera
    pvpython pvrender.py scene.pvsm --interact --si

COLORMAPS

Selected presets for --cb-colormap (complete list: --list-colormaps):

    Sequential, perceptually uniform
        Viridis, Plasma, Inferno, Magma, Cividis, Fast (Blues), Fast (Reds)
    Sequential
        Blues, Greens, Reds, Oranges, Purples, BuGn, BuPu, Grayscale, Linear Green (Gr4L),
        Black-Body Radiation, X Ray, Black, Blue and White
    Diverging
        Cool to Warm, Cool to Warm (Extended), Warm to Cool, Warm to Cool (Extended),
        Blue Orange (divergent), CIELab Blue to Red, Cold and Hot, BrBG, PRGn, PiYG, PuOr, BuRd,
        Blue - Green - Orange, Yellow - Gray - Blue, Gray and Red,
        Green-Blue Asymmetric Divergent (62Blbc), erdc_iceFire_H, erdc_iceFire_L
    Rainbow and multi-hue
        Fast, Turbo, Jet, Spectrum, Haze, Rainbow Uniform, Rainbow Desaturated,
        Rainbow Blended White, Rainbow Blended Black, Rainbow Blended Grey,
        Blue to Red Rainbow, erdc_rainbow_bright, erdc_rainbow_dark
"""

# The docstring is the manual: --help prints it, and unit tests compare its options with
# build_parser() and parse its examples.
#
# main() loads the state, selects the views, checks the data files, applies the options and
# saves the outputs. To add an option, document it above, define it in build_parser() and apply
# it in main(). Settings that depend on the data of the rendered frames belong in FrameSettings.
#
# ----------------------------------------------------------------
# MIT License
#
# Copyright (c) 2026: Ken Igeta.
#
# Permission is hereby granted, free of charge, to any person obtaining a copy of this software
# and associated documentation files (the "Software"), to deal in the Software without
# restriction, including without limitation the rights to use, copy, modify, merge, publish,
# distribute, sublicense, and/or sell copies of the Software, and to permit persons to whom the
# Software is furnished to do so, subject to the following conditions:
#
# The above copyright notice and this permission notice shall be included in all copies or
# substantial portions of the Software.
#
# THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING
# BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND
# NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM,
# DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
# OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.
# ----------------------------------------------------------------

# Plain Python can import this module without ParaView, for --help and the unit tests
try:
    import paraview
except ImportError:
    paraview = None
else:
    from paraview import servermanager
    from paraview.simple import (
        AssignViewToLayout, GetAnimationScene, GetLayout, GetLayouts, GetParaViewVersion,
        GetSources, GetTimeKeeper, GetViews, GetViewsInLayout, Interact, LoadPalette, LoadState,
        PythonAnimationCue, RemoveLayout, Render, SaveAnimation, SaveExtracts, SaveScreenshot,
        SaveState, SetActiveSource, _DisableFirstRenderCameraReset)

import argparse
import ast
import contextlib
import datetime
import functools
import itertools
import math
import os
import re
import sys
import traceback
import types
import xml.etree.ElementTree as ET
from collections import Counter, namedtuple
from os.path import abspath, dirname

# ----------------------------------------------------------------
# General helpers
# ----------------------------------------------------------------

def warn(msg):
    """Print a warning to stderr."""
    print(f"warning: {msg}", file=sys.stderr)


@functools.lru_cache(maxsize=None)
def warn_once(msg):
    """Print a warning to stderr, the same one only once."""
    warn(msg)


def print_table(what, columns, rows):
    """Print numbered rows of strings. columns = [(title, width), ...]; the last column is not
    padded."""
    if not rows:
        print(f"No {what} found.")
        return

    def print_row(number, cells):
        padded = [f"{cell:<{width}}" for cell, (_, width) in zip(cells, columns)]
        print("  ".join([f"  {number:>3}", *padded[:-1], cells[-1]]))

    print_row('#', [title for title, _ in columns])
    print_row('---', ['-' * width for _, width in columns])
    for i, cells in enumerate(rows, 1):
        print_row(i, cells)


def check_index(flag, what, n, count):
    """Raise SystemExit unless n is a 1-based index of count items."""
    if not 1 <= n <= count:
        raise SystemExit(f"error: {flag}: {what} index {n} out of range "
                         f"(found {count} {what}{'s' if count != 1 else ''})")


def fit_to_box(width, height, n):
    """Scale (width, height) so its longest side is n, preserving the aspect ratio."""
    scale = n / max(width, height)
    return max(1, round(width * scale)), max(1, round(height * scale))


def resolve_size(values, current):
    """The (width, height) of a size option: [longest side] scales current, [width, height] is
    exact."""
    return fit_to_box(*current, values[0]) if len(values) == 1 else tuple(values)


# -- Ranges: (min, max), or None without data --

def range_union(a, b):
    """The union of two ranges. An empty (min > max) or NaN range b counts as None."""
    if b is None or not b[0] <= b[1]:
        return a
    return tuple(b) if a is None else (min(a[0], b[0]), max(a[1], b[1]))


def union_of(ranges):
    """The union of any number of ranges."""
    return functools.reduce(range_union, ranges, None)


def apply_sym(lo, hi):
    """Expand [lo, hi] to [-A, A] with A = max(|lo|, |hi|)."""
    A = max(abs(lo), abs(hi))
    return -A, A


def pad_range(lo, hi, frac=0.05, log=False):
    """Add frac of the span on each side of [lo, hi], with log=True in log10 space (lo > 0)."""
    if log:
        if lo <= 0 or hi <= 0:
            raise ValueError(f"pad_range: a log range needs positive bounds, got [{lo}, {hi}]")
        lo, hi = pad_range(math.log10(lo), math.log10(hi), frac)
        return 10 ** lo, 10 ** hi
    margin = frac * (hi - lo)
    return lo - margin, hi + margin


# -- Per-frame ranges: entries [[t, min, max], ...] sorted by t --

def range_times(times, at_time, mode):
    """The times a range is computed from. Without at_time: the frame times. With at_time, the
    time of a screenshot outside them, by mode:
        'all'   - the frame times and at_time
        'grow'  - the frame times before at_time, and at_time
        'clamp' - at_time"""
    if at_time is None:
        return list(times)
    others = {'all': times, 'grow': [t for t in times if t < at_time], 'clamp': []}[mode]
    return [*others, at_time]


def collect_entries(range_at, times, label):
    """The entries of the ranges range_at(t). Warns about times without a range."""
    ranges = [(t, range_at(t)) for t in times]
    entries = [[t, *r] for t, r in ranges if r is not None]
    if not entries:
        warn(f"{label}: no data range found (nothing visible with readable data); range left "
             f"as in state")
    elif len(entries) < len(ranges):
        warn(f"{label}: no data range found in {len(ranges) - len(entries)} frame(s); those "
             f"frames skipped")
    return entries


def grow_entries(entries):
    """The entries with running minima and maxima, so the range never shrinks."""
    out = []
    for t, lo, hi in entries:
        if out:
            lo, hi = min(out[-1][1], lo), max(out[-1][2], hi)
        out.append([t, lo, hi])
    return out


def apply_ranges(ranges, t):
    """Apply per-frame ranges [(set_range, entries), ...] with the entry nearest to time t."""
    for set_range, entries in ranges:
        _, lo, hi = min(entries, key=lambda e: abs(e[0] - t))
        set_range(lo, hi)


# ----------------------------------------------------------------
# Pipeline inspection
#
# - GetDisplayProperties, GetRepresentation and GetScalarBar create missing proxies,
#   view.Representations does not.
# - A proxy calls its VTK methods by the name looked up last: don't store such a method, and
#   don't nest calls like layout.SetSize(*f(layout.GetSize())).
# ----------------------------------------------------------------

def is_render_view(view):
    return view.IsA("vtkSMRenderViewProxy")


def source_name(source):
    """The registration name of source."""
    gid = source.GetGlobalIDAsString()
    return next((name for (name, _), other in GetSources().items()
                 if other.GetGlobalIDAsString() == gid), source.GetXMLName())


def drawn_representations(view):
    """Yield (representation, source, output port) for everything view draws. Chart
    representations have Visibility 1 for every source, but draw only their visible series."""
    for rep in view.Representations:
        props = rep.ListProperties()
        if 'Input' not in props or 'Visibility' not in props or not rep.Visibility:
            continue
        if 'SeriesVisibility' in props and not list(rep.SeriesVisibility):
            continue
        prop = rep.SMProxy.GetProperty('Input')
        source = servermanager._getPyProxy(prop.GetProxy(0))
        if source is not None:
            yield rep, source, prop.GetOutputPortForConnection(0)


def scalar_bars(view):
    """The scalar bar representations of view, also hidden ones."""
    return [rep for rep in view.Representations
            if rep.GetXMLName() == 'ScalarBarWidgetRepresentation']


def input_proxies(proxy):
    """The proxies connected to the input properties of proxy."""
    props = map(proxy.GetProperty, proxy.ListProperties())
    return [item for prop in props if isinstance(prop, servermanager.InputProperty)
            for item in prop if item is not None]


def property_text(proxy, name):
    """The first value of a string property, '' if it is missing or unset."""
    if name not in proxy.ListProperties():
        return ''
    value = proxy.GetPropertyValue(name)
    if not isinstance(value, str):
        value = next(iter(value or []), '')
    return str(value)


def refresh_chart_representations(views, t):
    """Pass the block selection of charts of composite data to VTK. ParaView restores it on the
    proxy when the input is first executed, here at time t."""
    for view in views:
        for rep, source, _ in drawn_representations(view):
            if 'SeriesVisibility' in rep.ListProperties():
                source.UpdatePipeline(t)
                rep.SMProxy.UpdateVTKObjects()


# ----------------------------------------------------------------
# State files and Python scripts
# ----------------------------------------------------------------

def paraview_version_warning(version):
    """A warning message if version (major, minor) is older than 6.0, else None."""
    if tuple(version) < (6, 0):
        return (f"ParaView {version[0]}.{version[1]} detected; pvrender requires ParaView 6.0 "
                f"or newer and may not work correctly")
    return None


def parse_filenames(filenames_str):
    """Parse --filenames "{'reader': 'path', ...}" to the filenames argument of LoadState:
    [{'name': 'reader', 'FileName': '<absolute path>'}, ...]"""
    try:
        filenames = ast.literal_eval(filenames_str)
    except (ValueError, SyntaxError) as e:
        raise ValueError(f"Failed to parse --filenames argument: {e}")
    if not isinstance(filenames, dict):
        raise ValueError("--filenames argument must be a dictionary")
    return [{'name': name, 'FileName': abspath(path)} for name, path in filenames.items()]


def load_state(args):
    """Load the state file, or run the Python script, with redirected data files."""
    is_script = args.statefile.lower().endswith('.py')
    load = load_python_state if is_script else LoadState
    load(args.statefile,
        data_directory=args.datadir,
        filenames=args.filenames,
        restrict_to_data_directory=args.restrict_to_datadir)
    # After loading: a script gets the camera reset of its first Render(), as in pvpython
    _DisableFirstRenderCameraReset()
    SetActiveSource(None)


def locate_in_datadir(path, datadir):
    """The file or folder that replaces path with --datadir, or None. Tries the file name, then
    longer and longer ends of path directly below datadir, as ParaView does for a .pvsm."""
    parts = [p for p in re.split(r'[\\/]', path) if p not in ('', '.', '..')]
    for i in reversed(range(len(parts))):
        candidate = '/'.join([datadir, *parts[i:]])
        if os.path.exists(candidate):
            return abspath(candidate)
    return None


def load_python_state(path, data_directory, filenames, restrict_to_data_directory):
    """Run a ParaView Python script, with the arguments of LoadState. File names are redirected
    where the script creates its readers. Its output calls are skipped with a warning."""
    simple = paraview.simple
    new_files = {item['name']: item['FileName'] for item in filenames or []}
    mapped = set()

    def redirect(value):
        if isinstance(value, (list, tuple)):
            return [redirect(v) for v in value]
        if not data_directory or not value:
            return value
        found = locate_in_datadir(value, data_directory)
        if found is None and restrict_to_data_directory:
            raise SystemExit(f"{value} not found in --datadir")
        return found or value

    def redirecting(create):
        @functools.wraps(create)
        def wrapper(*args, **kwargs):
            for key in kwargs:
                if 'filename' in key.lower():   # also CaseFileName, QFileName, ...
                    kwargs[key] = redirect(kwargs[key])
            name = kwargs.get('registrationName')
            if name in new_files and 'FileName' in kwargs:
                kwargs['FileName'] = new_files[name]
                mapped.add(name)
            return create(*args, **kwargs)
        return wrapper

    def skipped(name):
        return lambda *args, **kwargs: warn(
            f"{path}: {name}() is skipped; use the options of pvrender for output")

    # Sources only: the file name of a writer is an output
    patches = {name: redirecting(f) for name, f in vars(simple).items()
               if getattr(f, '__paraview_create_object_module', None) is servermanager.sources}
    open_data_file = simple.OpenDataFile
    patches['OpenDataFile'] = lambda filename, **kwargs: open_data_file(
        redirect(filename), **kwargs)
    for name in ('SaveScreenshot', 'SaveAnimation', 'SaveExtracts', 'SaveState', 'Interact'):
        patches[name] = skipped(name)

    originals = {name: getattr(simple, name) for name in patches}
    version = paraview.compatibility.major, paraview.compatibility.minor
    vars(simple).update(patches)
    try:
        run_file(path, '__main__')
    except SystemExit as e:
        if e.code:
            raise SystemExit(f"error: {path} stopped: {e.code}")
    except Exception:
        traceback.print_exc()
        raise SystemExit(f"error: {path} failed; if its data files have moved, use --datadir "
                         f"or --filenames")
    finally:
        vars(simple).update(originals)
        paraview.compatibility.major, paraview.compatibility.minor = version

    unmapped = sorted(set(new_files) - mapped)
    if unmapped:
        raise SystemExit(f"error: --filenames: {path} creates no reader with a FileName named "
                         f"{', '.join(map(repr, unmapped))}")
    for view in GetViews():
        if GetLayout(view) is None:
            AssignViewToLayout(view)
    # Makes the time steps of programmable sources and filters known
    for source in GetSources().values():
        source.UpdatePipelineInformation()


# ----------------------------------------------------------------
# Readers and data files
# ----------------------------------------------------------------

def find_readers(views):
    """Every source with a FileName or FileNames property:
    [{'name': registration name, 'paths': [str], 'used': bool}, ...]
    used: the reader is upstream of something drawn in views."""
    upstream = set()
    stack = [proxy for view in views for rep, _, _ in drawn_representations(view)
             for proxy in input_proxies(rep)]
    while stack:
        proxy = stack.pop()
        gid = proxy.GetGlobalIDAsString()
        if gid not in upstream:
            upstream.add(gid)
            stack.extend(input_proxies(proxy))

    readers = []
    for (name, _), source in GetSources().items():
        file_props = {'FileName', 'FileNames'}.intersection(source.ListProperties())
        if not file_props:
            continue
        paths = []
        for prop in sorted(file_props):
            value = source.GetPropertyValue(prop)
            paths += [value] if isinstance(value, str) else list(value or [])
        readers.append({'name': name, 'paths': [str(p) for p in paths if p],
                        'used': source.GetGlobalIDAsString() in upstream})
    return readers


def print_readers(readers):
    """Print the readers (--list-readers), one line per path."""
    width = max([30, *(len(r['name']) for r in readers)])
    next_line = '\n' + ' ' * (width + 15)   # the column of the path
    print_table('readers', [('Name', width), ('Used', 4), ('Path', 30)],
                [(r['name'], 'yes' if r['used'] else 'no',
                  next_line.join(r['paths']) or '(none)') for r in readers])


def parse_pvd_files(pvd_path):
    """The absolute paths of the files listed in a .pvd."""
    base = dirname(abspath(pvd_path))
    return [abspath(os.path.join(base, dataset.get('file')))
            for dataset in ET.parse(pvd_path).getroot().iter('DataSet') if dataset.get('file')]


def is_inside_dir(path, directory):
    """True if path is directory or lies below it."""
    path, directory = (os.path.normcase(abspath(p)) for p in (path, directory))
    try:
        return os.path.commonpath([path, directory]) == directory
    except ValueError:   # different drives
        return False


def check_data_paths(readers, datadir, keep):
    """Check the paths of the used readers (see find_readers). Returns two lists of
    "name: path":
        missing - files that don't exist, also those listed in a .pvd
        outside - with datadir, files outside it, except those of the readers in keep"""
    missing, outside = [], []
    for reader in readers:
        if not reader['used']:
            continue
        name = reader['name']
        for path in reader['paths']:
            if not os.path.exists(path):
                missing.append(f"{name}: {path}")
            elif path.lower().endswith('.pvd'):
                try:
                    missing += [f"{name}: {file}" for file in parse_pvd_files(path)
                                if not os.path.exists(file)]
                except (ET.ParseError, OSError) as e:
                    missing.append(f"{name}: {path} (cannot read the .pvd: {e})")
            if datadir is not None and name not in keep and not is_inside_dir(path, datadir):
                outside.append(f"{name}: {path}")
    return missing, outside


def check_readers(args, views):
    """Apply --list-readers, and stop on an unknown --keep-path or on missing data files or
    files outside --datadir (with --allow-missing-data, warn)."""
    readers = find_readers(views)
    if args.list_readers:
        print_readers(readers)

    names = [r['name'] for r in readers]
    unknown = [n for n in args.keep_path if n not in names]
    if unknown:
        raise SystemExit(f"error: --keep-path: no reader named {', '.join(map(repr, unknown))}; "
                         f"available: {names} (see --list-readers)")

    missing, outside = check_data_paths(readers, args.datadir, args.keep_path)
    problems = []
    if missing:
        problems.append("\n  ".join(["data files not found:", *missing]))
    if outside:
        problems.append("\n  ".join([
            "readers still point outside --datadir (the file was not found there, so ParaView "
            "kept the state's original path):", *outside,
            "Use --keep-path NAME for files that intentionally live elsewhere."]))
    if problems and not args.allow_missing_data:
        raise SystemExit("\n".join("error: " + problem for problem in problems))
    for problem in problems:
        warn(problem)


# ----------------------------------------------------------------
# Layouts and views
# ----------------------------------------------------------------

def resolve_layout_index(value, names):
    """The 0-based layout index for a 1-based index or an exact layout name."""
    try:
        i = int(value)
    except ValueError:
        i = None
    if i is not None and 1 <= i <= len(names):
        return i - 1
    if value in names:
        return names.index(value)
    if i is not None:
        raise SystemExit(f"error: --layout {i} out of range, must be between 1 and {len(names)}")
    raise SystemExit(f"error: --layout: layout '{value}' not found; available: {names}")


def select_views(args):
    """Apply --list-layouts, --layout, --list-views and --view. Returns the layout and its
    views to render, and removes the other layouts."""
    layouts = [(name, layout) for (name, _), layout in GetLayouts().items()]
    if args.list_layouts:
        print_table('layouts', [('Name', 30), ('Size', 15)],
                    [(name, '{} x {}'.format(*layout.GetSize())) for name, layout in layouts])

    name, layout = layouts.pop(resolve_layout_index(args.layout, [name for name, _ in layouts]))
    views = GetViewsInLayout(layout)
    if args.list_views:
        print("Layout '{}' ({} x {}):".format(name, *layout.GetSize()))
        print_table('views', [('Type', 25), ('Size', 15)],
                    [(view.GetXMLName(), '{} x {}'.format(*view.ViewSize)) for view in views])

    for _, other in layouts:
        RemoveLayout(other)
    if args.view > 0:
        check_index('--view', 'view', args.view, len(views))
        views = [views[args.view - 1]]
    return layout, views


def set_size(args, layout, views):
    """Apply --size. Returns the layout or single view to save, and its resolution."""
    size = resolve_size(args.size, layout.GetSize())
    layout.SetSize(*size)
    target = layout
    if args.view > 0:
        target, size = views[0], tuple(views[0].ViewSize)
    if args.image_resolution[0] > 0:
        size = resolve_size(args.image_resolution, size)
    return target, size


# ----------------------------------------------------------------
# Time steps and frames
# ----------------------------------------------------------------

@contextlib.contextmanager
def restored_time():
    """Restore the time of the animation scene at the end of the with block."""
    time_keeper = GetAnimationScene().TimeKeeper
    time = time_keeper.Time
    try:
        yield
    finally:
        time_keeper.Time = time


def apply_interp_interval(dt):
    """Set DiscreteTimeStepInterval on every Temporal Interpolator, and the animation to the
    new time steps. Warns about other sources that add time steps."""
    interpolators = [source for source in GetSources().values()
                     if source.GetXMLName() == 'TemporalInterpolator']
    if not interpolators:
        raise SystemExit("error: --interp-interval: no Temporal Interpolator in the state")
    for source in interpolators:
        source.DiscreteTimeStepInterval = dt
        source.UpdatePipelineInformation()   # updates the time steps of the TimeKeeper
    GetAnimationScene().UpdateAnimationUsingDataTimeSteps()

    time_keeper = GetTimeKeeper()
    suppressed = {s.GetGlobalIDAsString() for s in time_keeper.SuppressedTimeSources}
    others = [source_name(source) for source in time_keeper.TimeSources
              if source.GetGlobalIDAsString() not in suppressed
              and source.GetXMLName() != 'TemporalInterpolator'
              and len(getattr(source, 'TimestepValues', None) or []) > 0]
    if others:
        warn('these sources still add their own time steps to the animation '
             '(set "Ignore Time" on them in ParaView): ' + ', '.join(others))


def sequence_frame_times(start_time, end_time, n_frames):
    """The frame times of a 'Sequence' animation: n_frames evenly spaced from start_time to
    end_time."""
    if n_frames <= 1:
        return [start_time]
    step = (end_time - start_time) / (n_frames - 1)
    return [start_time + i * step for i in range(n_frames)]


def animation_frame_times(scene):
    """The times of the frames that the FrameWindow of SaveAnimation counts: the data time steps
    in 'Snap To TimeSteps' mode (none for static data), else NumberOfFrames times."""
    if scene.PlayMode == 'Snap To TimeSteps':
        return list(scene.TimeKeeper.TimestepValues)
    return sequence_frame_times(scene.StartTime, scene.EndTime, scene.NumberOfFrames)


def resolve_frame_window(start, end, stride, n_frames):
    """The validated (start, end) frame window; a negative end means the last frame."""
    if end < 0:
        end = n_frames - 1
    if stride < 1:
        raise SystemExit(f"error: --frame-stride must be >= 1, got {stride}")
    if not (0 <= start <= end < n_frames):
        raise SystemExit(
            f"error: frame window [{start}, {end}] invalid; need 0 <= start <= end < {n_frames} "
            f"(the animation has {n_frames} frame{'s' if n_frames != 1 else ''})")
    return start, end


def select_frames(args):
    """Apply --time and the --frame-* options. Returns the time, the times of the frames, and the
    first and last frame."""
    scene = GetAnimationScene()
    time = scene.EndTime if args.time == math.inf else args.time
    scene.TimeKeeper.Time = time
    frame_times = animation_frame_times(scene)
    start, end = resolve_frame_window(
        args.frame_start, args.frame_end, args.frame_stride, max(1, len(frame_times)))
    return time, frame_times[start:end + 1:args.frame_stride] or [time], [start, end]


# Callbacks of the animation cues, by the global id of the cue
_tick_callbacks = {}


@contextlib.contextmanager
def tick_callback(callback):
    """Call callback(time) before each frame that is saved in the with block."""
    cue = PythonAnimationCue()
    key = cue.GetGlobalIDAsString()
    _tick_callbacks[key] = callback
    # The script has a namespace of its own and finds this module in sys.modules (run_as_module)
    cue.Script = f"""
def start_cue(self): pass

def tick(self):
    from paraview.simple import GetAnimationScene
    from {__name__} import _tick_callbacks
    _tick_callbacks[{key!r}](GetAnimationScene().TimeKeeper.Time)

def end_cue(self): pass
"""
    cues = GetAnimationScene().Cues
    cues.append(cue)
    try:
        yield
    finally:
        cues.remove(cue)
        del _tick_callbacks[key]


# ----------------------------------------------------------------
# Colorbars (--cb-*). colorbars is a dict {n: Colorbar} with n from 1.
# ----------------------------------------------------------------

# lut: the color map proxy; field_assoc: 'POINTS' or 'CELLS';
# sources: [(name, source, representation), ...] drawn with this array and color map
Colorbar = namedtuple('Colorbar', 'lut array_name field_assoc sources')

# The data information of ColorArrayName associations and of chart AttributeTypes
_ATTRIBUTE_INFO = {'POINTS': 'GetPointDataInformation',
                   'CELLS': 'GetCellDataInformation',
                   'Point Data': 'GetPointDataInformation',
                   'Cell Data': 'GetCellDataInformation',
                   'Row Data': 'GetRowDataInformation'}


def enumerate_colorbars(views):
    """The colorbars of the render views: one per array (name and association) and color map,
    ordered by view, then by source."""
    colorbars = {}
    for view in filter(is_render_view, views):
        reps = {source.GetGlobalIDAsString(): rep
                for rep, source, port in drawn_representations(view) if port == 0}
        for (name, _), source in GetSources().items():
            rep = reps.get(source.GetGlobalIDAsString())
            lut = getattr(rep, 'LookupTable', None)
            color_array = getattr(rep, 'ColorArrayName', None)
            if lut is None or not color_array or not color_array[1]:
                continue
            field_assoc, array_name = color_array[0], color_array[1]
            colorbar = colorbars.setdefault(
                (array_name, field_assoc, lut.GetGlobalIDAsString()),
                Colorbar(lut, array_name, field_assoc, []))
            colorbar.sources.append((name, source, rep))
    return list(colorbars.values())


def lut_range(lut):
    """The range of a color map. A categorical one can have none."""
    points = list(lut.RGBPoints)
    return (points[0], points[-4]) if points else None


def print_colorbars(colorbars):
    """Print the colorbars (--list-colorbars)."""
    rows, owners = [], {}
    for n, cb in colorbars.items():
        current = lut_range(cb.lut)
        text = "[{:.6g}, {:.6g}]".format(*current) if current else "(unknown)"
        owner = owners.setdefault(cb.lut.GetGlobalIDAsString(), n)
        lut_name = servermanager.ProxyManager().GetProxyName('lookup_tables', cb.lut)
        if owner != n:
            text += f"  (color map of {owner})"
        elif lut_name.startswith('Separate_'):
            text += "  (separate color map)"
        rows.append((cb.array_name, cb.field_assoc, text))
    print_table('colorbars', [('Array', 30), ('Field', 8), ('Current range', 20)], rows)


def colormap_names():
    """The names of all color map presets."""
    presets = servermanager.vtkSMTransferFunctionPresets.GetInstance()
    return [presets.GetPresetName(i) for i in range(presets.GetNumberOfPresets())]


def colormap_key(name):
    """The key by which --cb-colormap finds a preset. Some names end with ' (matplotlib)' in
    ParaView 6.0, but not in later versions."""
    return name.lower().removesuffix(' (matplotlib)')


def print_colormaps():
    """Print the sorted preset names in up to three columns (--list-colormaps)."""
    names = sorted(colormap_names())
    width = max(map(len, names))
    n_columns = max(1, min(3, 120 // (width + 8)))
    print(f"Available colormaps ({len(names)} total):")
    cells = [f"  {i:>3}  {name:<{width}}" for i, name in enumerate(names, 1)]
    for i in range(0, len(cells), n_columns):
        print("".join(cells[i:i + n_columns]).rstrip())


def validate_colorbar_args(args, n_colorbars):
    """Check the indices of the --cb-* options and their combinations."""
    modes = {'--cb-range': {item[0] for item in args.cb_range},
             '--cb-data-range-all': set(args.cb_data_range_all),
             '--cb-data-range-clamp': set(args.cb_data_range_clamp),
             '--cb-data-range-grow': set(args.cb_data_range_grow)}
    for (flag_a, a), (flag_b, b) in itertools.combinations(modes.items(), 2):
        if a & b:
            raise SystemExit(f"error: colorbar index {sorted(a & b)} appears in both "
                             f"{flag_a} and {flag_b}")

    data_all, sym = modes['--cb-data-range-all'], set(args.cb_sym)
    without_data_range = sym.difference(data_all, args.cb_data_range_clamp,
                                        args.cb_data_range_grow)
    if without_data_range:
        raise SystemExit(f"error: --cb-sym {sorted(without_data_range)}: each index must also "
                         f"appear in a --cb-data-range-* flag")

    shared = set()
    for group in args.cb_share:
        members = set(group)
        if len(members) < 2:
            raise SystemExit(f"error: --cb-share {group}: needs at least two different indices")
        if members - data_all:
            raise SystemExit(f"error: --cb-share {sorted(members - data_all)}: each index must "
                             f"also appear in --cb-data-range-all")
        if members & shared:
            raise SystemExit(f"error: colorbar index {sorted(members & shared)} appears in two "
                             f"--cb-share groups")
        if members & sym and members - sym:
            raise SystemExit(f"error: --cb-share {sorted(members)}: --cb-sym is missing for "
                             f"{sorted(members - sym)}; give it for all colorbars of the group "
                             f"or for none")
        shared |= members

    # --cb-sym and --cb-share indices are also in modes
    indices = {**modes,
               '--cb-colormap': {item[0] for item in args.cb_colormap},
               '--cb-discretize': {item[0] for item in args.cb_discretize},
               '--cb-title': {item[0] for item in args.cb_title}}
    for flag, numbers in indices.items():
        for n in sorted(numbers):
            check_index(flag, 'colorbar', n, n_colorbars)


def apply_colorbar_appearance(args, colorbars, views):
    """Apply --cb-colormap, --cb-discretize and --cb-title."""
    presets = {colormap_key(name): name for name in colormap_names()} if args.cb_colormap else {}
    for n, name in args.cb_colormap:
        if colormap_key(name) not in presets:
            raise SystemExit(f"error: --cb-colormap: unknown colormap preset '{name}' "
                             f"(see --list-colormaps)")
        colorbars[n].lut.ApplyPreset(presets[colormap_key(name)], True)   # True: keep the range

    for n, steps in args.cb_discretize:
        colorbars[n].lut.Discretize = 1
        colorbars[n].lut.NumberOfTableValues = steps

    for n, title in args.cb_title:
        bars = [bar for view in views for bar in scalar_bars(view)
                if bar.LookupTable == colorbars[n].lut]
        for bar in bars:
            bar.Title = title
        if not bars:
            warn(f"colorbar {n}: no scalar bar is shown for '{colorbars[n].array_name}'; "
                 f"--cb-title ignored")


# -- Data ranges --

def shown_component(lut, n_components, rep, field_assoc):
    """The component by which rep draws an array with n_components, for GetComponentRange: -1 is
    the magnitude, or the value of a scalar. For a selected component that the array lacks,
    ParaView 6.2 draws the magnitude of point data on surfaces, lines and points, otherwise the
    last component (not checked for volumes)."""
    if n_components == 1 or lut.VectorMode != 'Component':
        return -1
    if lut.VectorComponent < n_components:
        return lut.VectorComponent
    magnitude = (field_assoc == 'POINTS' and rep.InterpolateScalarsBeforeMapping
                 and not lut.InterpretValuesAsCategories
                 and rep.Representation not in ('3D Glyphs', 'Point Gaussian', 'Slice', 'Volume'))
    return -1 if magnitude else n_components - 1


def colorbar_range_at(cb, t):
    """The range of what the colorbar cb shows at time t, over all its sources, or None."""
    getter = _ATTRIBUTE_INFO.get(cb.field_assoc)
    if getter is None:
        return None
    GetAnimationScene().TimeKeeper.Time = t
    ranges = []
    for name, source, rep in cb.sources:
        try:
            source.UpdatePipeline(t)
            array = getattr(source.GetDataInformation(), getter)().GetArrayInformation(
                cb.array_name)
            if array is not None:
                ranges.append(array.GetComponentRange(shown_component(
                    cb.lut, array.GetNumberOfComponents(), rep, cb.field_assoc)))
        except Exception as e:
            warn(f"cannot read range of '{cb.array_name}' from '{name}': {e}")
    return union_of(ranges)


def colorbar_range(cb):
    """The range of what the colorbar cb shows over all time steps, or None."""
    time_keeper = GetAnimationScene().TimeKeeper
    times = list(time_keeper.TimestepValues) or [time_keeper.Time]
    with restored_time():
        return union_of([colorbar_range_at(cb, t) for t in times])


def set_lut_range(lut, lo, hi):
    """Set the range of a color map, and keep ParaView from changing it with the time."""
    lut.AutomaticRescaleRangeMode = "Never"
    lut.RescaleTransferFunction(lo, hi)


def update_colorbar_data_ranges(views, t):
    """Set the Min/Max text of the colorbars in views to the data at time t. A render updates
    this text only after drawing it."""
    for view in views:
        if any(bar.Visibility and bar.DrawDataRange for bar in scalar_bars(view)):
            for rep, source, _ in drawn_representations(view):
                if hasattr(rep.SMProxy, 'UpdateScalarBarRange'):
                    source.UpdatePipeline(t)
                    rep.SMProxy.UpdateScalarBarRange(view.SMProxy, False)


# -- Static ranges: --cb-range, --cb-data-range-all, --cb-share --

def share_ranges(ranges, groups):
    """ranges = {n: range} with the range of each colorbar in a group replaced by the union of
    the group."""
    return {**ranges, **{n: union_of(ranges[m] for m in group) for group in groups for n in group}}


def apply_static_colorbar_ranges(args, colorbars):
    """Apply --cb-range and --cb-data-range-all, the latter with --cb-share and --cb-sym."""
    applied = {}   # {n: range}, in the order applied

    def set_range(n, lo, hi):
        set_lut_range(colorbars[n].lut, lo, hi)
        applied[n] = (lo, hi)

    for n, lo, hi in args.cb_range:
        set_range(n, lo, hi)

    own = {n: colorbar_range(colorbars[n]) for n in args.cb_data_range_all}
    ranges = share_ranges(own, args.cb_share)
    # Groups last: their range wins over that of another colorbar with the same color map
    shared = {n for group in args.cb_share for n in group}
    for n in sorted(ranges, key=lambda n: n in shared):
        if own[n] is None:
            warn(f"colorbar {n}: no data range found for '{colorbars[n].array_name}'; "
                 + ("range left as in state" if ranges[n] is None
                    else "using the range of its --cb-share group"))
        if ranges[n] is not None:
            set_range(n, *(apply_sym(*ranges[n]) if n in args.cb_sym else ranges[n]))

    per_frame = {*args.cb_data_range_clamp, *args.cb_data_range_grow}
    for group in args.cb_share:
        if group[0] in applied:
            warn_unless_common_range(group, applied, per_frame, colorbars)
    warn_replaced_static_ranges(applied, per_frame, shared, colorbars)


def warn_unless_common_range(group, applied, per_frame, colorbars):
    """Warn when the colorbars of a --cb-share group don't show the range of the group: another
    colorbar needs a different range on the same color map, or ParaView changed the range."""
    flag = f"--cb-share {' '.join(map(str, group))}"
    lo, hi = applied[group[0]]
    luts = [colorbars[n].lut for n in group]
    replaced = False
    for n in sorted({*applied, *per_frame}.difference(group)):
        if colorbars[n].lut not in luts:
            continue
        if n in per_frame:
            warn(f"{flag}: colorbar {n} uses a color map of the group; its per-frame range "
                 f"replaces the common range")
        elif applied[n] != (lo, hi):
            a, b = applied[n]
            warn(f"{flag}: colorbar {n} uses a color map of the group, but its range would be "
                 f"[{a:.6g}, {b:.6g}] instead of [{lo:.6g}, {hi:.6g}]; a color map has only one "
                 f"range")
            replaced = True
    if replaced:
        return

    ranges = {n: lut_range(colorbars[n].lut) for n in sorted(set(group))}
    ranges = {n: r for n, r in ranges.items() if r}
    tol = 1e-9 * max(abs(lo), abs(hi))
    if any(max(bounds) - min(bounds) > tol for bounds in zip(*ranges.values())):
        found = ", ".join(f"colorbar {n} [{a:.6g}, {b:.6g}]" for n, (a, b) in ranges.items())
        warn(f"{flag}: the colorbars did not get one common range ({found}), e.g. because of a "
             f"log-scale color map and data <= 0")


def warn_replaced_static_ranges(applied, per_frame, shared, colorbars):
    """Warn about static ranges replaced by another colorbar with the same color map: by a
    per-frame range, else by the static range applied last. warn_unless_common_range covers
    the color maps of --cb-share groups."""
    group_luts = [colorbars[n].lut for n in shared]
    for n in applied:
        lut = colorbars[n].lut
        if lut in group_luts:
            continue
        dynamic = [m for m in sorted(per_frame) if colorbars[m].lut == lut]
        used = dynamic[0] if dynamic else [m for m in applied if colorbars[m].lut == lut][-1]
        if dynamic or applied[used] != applied[n]:
            warn_color_map_reused(n, used, 'range')


def warn_color_map_reused(n, used, what):
    warn(f"colorbar {n} uses the color map of colorbar {used}, which has only one range; the "
         f"{what} of colorbar {n} is ignored")


# -- Per-frame ranges: --cb-data-range-clamp, --cb-data-range-grow --

def compute_colorbar_ranges(args, colorbars, times, at_time=None):
    """The per-frame ranges for apply_ranges, from the data at range_times(times, at_time). Of
    several colorbars with one color map, the first gets its ranges."""
    modes = {**dict.fromkeys(args.cb_data_range_clamp, 'clamp'),
             **dict.fromkeys(args.cb_data_range_grow, 'grow')}
    for n in modes:   # the data ranges are read at changing times
        colorbars[n].lut.AutomaticRescaleRangeMode = "Never"

    per_frame, owners = [], {}   # owners: {global id of the color map: n}
    with restored_time():
        for n, mode in sorted(modes.items()):
            cb = colorbars[n]
            lut_id = cb.lut.GetGlobalIDAsString()
            if lut_id in owners:
                if at_time is None:   # warn only for the frames, not again for a screenshot
                    warn_color_map_reused(n, owners[lut_id], 'per-frame range')
                continue
            entries = collect_entries(
                functools.partial(colorbar_range_at, cb), range_times(times, at_time, mode),
                f"colorbar {n} ('{cb.array_name}')")
            if mode == 'grow':
                entries = grow_entries(entries)
            if n in args.cb_sym:
                entries = [[t, *apply_sym(lo, hi)] for t, lo, hi in entries]
            if entries:
                owners[lut_id] = n
                per_frame.append((functools.partial(set_lut_range, cb.lut), entries))
    return per_frame


# ----------------------------------------------------------------
# Plots (--plot-*). plots is a dict {n: chart view} with n from 1.
# ----------------------------------------------------------------

_AXIS_ALIASES = {'x': 'Bottom', 'bottom': 'Bottom', 'y': 'Left', 'left': 'Left',
                 'top': 'Top', 'right': 'Right'}

# The values of SeriesPlotCorner that plot a series against an axis: 0 = bottom left,
# 1 = bottom right, 2 = top right, 3 = top left
_AXIS_CORNERS = {'Bottom': ('0', '1'), 'Left': ('0', '3'), 'Right': ('1', '2'), 'Top': ('2', '3')}


def normalize_axis(name):
    """The ParaView axis name for x, y, bottom, left, top or right (case-insensitive)."""
    try:
        return _AXIS_ALIASES[name.strip().lower()]
    except KeyError:
        raise argparse.ArgumentTypeError(
            f"unknown plot axis {name!r} (use one of: {', '.join(_AXIS_ALIASES)})")


def normalize_title(text):
    """text, or '' (no title) if it is blank."""
    return text if text.strip() else ''


def enumerate_plots(views):
    """The chart views, i.e. those with axis properties."""
    return [v for v in views if 'LeftAxisUseCustomRange' in v.ListProperties()]


def print_plots(plots):
    """Print the plots and their axes (--list-plots)."""
    if not plots:
        print("No plots found.")
    for n, view in plots.items():
        print(f"  {n:>3}  {view.GetXMLName():<20}  title: {getattr(view, 'ChartTitle', '')!r}")
        for axis in _AXIS_CORNERS:
            custom = 'on' if getattr(view, axis + 'AxisUseCustomRange', False) else 'off'
            lo = getattr(view, axis + 'AxisRangeMinimum', 0.0)
            hi = getattr(view, axis + 'AxisRangeMaximum', 0.0)
            log = 'on' if getattr(view, axis + 'AxisLogScale', False) else 'off'
            print(f"         {axis:<7} custom {custom:<3}  [{lo:.6g}, {hi:.6g}]  log {log}")


def build_plot_specs(args, n_plots):
    """Check the --plot-* options and merge them per axis: {(n, axis): {'mode': 'fixed', 'all',
    'grow', 'auto' or None, 'min', 'max', 'sym', 'log', 'title'}}. None: as in the state."""
    specs = {}

    def update(flag, n, axis, **values):
        check_index(flag, 'plot', n, n_plots)
        spec = specs.setdefault((n, axis), {'mode': None, 'min': None, 'max': None,
                                            'sym': False, 'log': None, 'title': None})
        if 'mode' in values and spec['mode'] not in (None, values['mode']):
            raise SystemExit(f"error: plot {n} axis {axis}: {flag} conflicts with another range "
                             f"mode ({spec['mode']}); use only one per axis")
        spec.update(values)

    for n, axis, lo, hi in args.plot_range:
        update('--plot-range', n, axis, mode='fixed', min=lo, max=hi)
    for n, axis in args.plot_data_range_all:
        update('--plot-data-range-all', n, axis, mode='all')
    for n, axis in args.plot_data_range_grow:
        update('--plot-data-range-grow', n, axis, mode='grow')
    for n, axis in args.plot_auto:
        update('--plot-auto', n, axis, mode='auto')
    for n, axis in args.plot_sym:
        update('--plot-sym', n, axis, sym=True)
    for n, axis, log in args.plot_log:
        update('--plot-log', n, axis, log=log)
    for n, axis, title in args.plot_axis_title:
        update('--plot-axis-title', n, axis, title=title)
    for n, _ in args.plot_title:
        check_index('--plot-title', 'plot', n, n_plots)

    for (n, axis), spec in specs.items():
        if spec['sym'] and spec['mode'] not in ('all', 'grow'):
            raise SystemExit(f"error: --plot-sym {n} {axis}: needs --plot-data-range-all or "
                             f"--plot-data-range-grow for the same axis")
        if spec['log']:
            check_log_axis(n, axis, spec)
    return specs


def check_log_axis(n, axis, spec):
    if spec['mode'] == 'fixed' and spec['min'] <= 0:
        raise SystemExit(f"error: plot {n} axis {axis} is logarithmic: a fixed range needs "
                         f"MIN > 0, got {spec['min']:g}")


def set_axis_range(view, axis, lo, hi):
    """Set the custom range [lo, hi] on an axis of a chart view."""
    setattr(view, axis + 'AxisUseCustomRange', 1)
    setattr(view, axis + 'AxisRangeMinimum', lo)
    setattr(view, axis + 'AxisRangeMaximum', hi)


def apply_plot_settings(specs, plots, titles):
    """Apply what doesn't depend on the data: fixed and automatic ranges, log scales, titles.
    titles = [(n, title), ...]"""
    for (n, axis), spec in sorted(specs.items()):
        view = plots[n]
        if spec['log'] is not None:
            setattr(view, axis + 'AxisLogScale', int(spec['log']))
        if getattr(view, axis + 'AxisLogScale', 0):
            check_log_axis(n, axis, spec)
        if spec['mode'] == 'fixed':
            set_axis_range(view, axis, spec['min'], spec['max'])
        elif spec['mode'] == 'auto':
            setattr(view, axis + 'AxisUseCustomRange', 0)
        if spec['title'] is not None:
            setattr(view, axis + 'AxisTitle', spec['title'])
    for n, title in titles:
        plots[n].ChartTitle = title


# -- Chart series --

_BLOCK_SUFFIX = re.compile(r'^(.*) \(([^()]*)\)$')
_PLOT_OVER_TIME_BLOCK = re.compile(r'stats|id=\d+')
_COMPONENT_SUFFIX = {'X': 0, 'Y': 1, 'Z': 2, 'Magnitude': -1}


def axis_series(series_visibility, plot_corners, axis):
    """The visible series plotted against axis. plot_corners is the flat [name, corner, ...]
    list of SeriesPlotCorner; other series are on corner 0."""
    flat = [str(v) for v in plot_corners]
    corners = dict(zip(flat[0::2], flat[1::2]))
    return [s for s in series_visibility if corners.get(s, '0') in _AXIS_CORNERS[axis]]


def split_block_suffix(series):
    """Split '<name> (<block label>)', a series of composite data, into (name, block label).
    Without a label: (series, None)."""
    m = _BLOCK_SUFFIX.match(series)
    return (m.group(1), m.group(2)) if m else (series, None)


def split_series_name(series, array_names):
    """The (array name, component) of a chart series, or None if it is not in array_names. The
    names are '<array>' (component -1) and '<array>_<X, Y, Z, Magnitude or number>', both also
    with the block label of Plot Data Over Time."""
    name, label = split_block_suffix(series)
    if label is None or not _PLOT_OVER_TIME_BLOCK.fullmatch(label):
        name = series
    if name in array_names:
        return name, -1
    array, _, suffix = name.rpartition('_')
    if array not in array_names:
        return None
    if suffix in _COMPONENT_SUFFIX:
        return array, _COMPONENT_SUFFIX[suffix]
    return (array, int(suffix)) if suffix.isdigit() else None


def array_range(attribute_info, name, component):
    array = attribute_info.GetArrayInformation(name)
    if array is None or component >= array.GetNumberOfComponents():
        return None
    return array.GetComponentRange(component)


def series_range_in(info, attribute, series):
    """The range of a chart series in one data information, or None."""
    attribute_info = getattr(info, _ATTRIBUTE_INFO[attribute])()
    names = [attribute_info.GetArrayInformation(i).GetName()
             for i in range(attribute_info.GetNumberOfArrays())]

    array = split_series_name(series, names)
    if array is not None:
        return array_range(attribute_info, *array)

    # The point coordinates, plotted as the series Points_X, ...
    if attribute == 'Point Data':
        _, component = split_series_name(series, ['Points']) or (None, None)
        if component in (0, 1, 2):
            return info.GetBounds()[2 * component:2 * component + 2]
        points = info.GetPointArrayInformation() if component is not None else None
        if points is not None:
            return points.GetComponentRange(component)

    # Statistics of Plot Data Over Time: the arrays min(<array>) and max(<array>) bound all
    # curves and bands of the series <array>
    array = split_series_name(series, [name[4:-1] for name in names
                                       if name.startswith('min(') and name.endswith(')')])
    if array is not None:
        name, component = array
        return union_of(array_range(attribute_info, f"{function}({name})", component)
                        for function in ('min', 'max'))
    return None


def series_range(infos, attribute, series):
    """The range of a chart series over infos, or None."""
    if attribute not in _ATTRIBUTE_INFO:
        return None
    return union_of(series_range_in(info, attribute, series) for info in infos)


def index_range(infos, attribute):
    """The range [0, n - 1] of the point, cell or row index over infos, or None."""
    getter = {'Point Data': 'GetNumberOfPoints', 'Cell Data': 'GetNumberOfCells',
              'Row Data': 'GetNumberOfRows'}.get(attribute)
    n = max(getattr(info, getter)() for info in infos) if getter else 0
    return (0.0, float(n - 1)) if n > 0 else None


def subset_info(source, port, selector, assembly='Hierarchy'):
    try:
        return source.SMProxy.GetSubsetDataInformation(port, selector, assembly)
    except Exception:
        return None


def block_selectors(rep):
    """The selectors of the blocks a chart representation shows, [] for all blocks. ParaView 6.0
    stores composite indices instead of selectors."""
    props = rep.ListProperties()
    if 'BlockSelectors' in props:
        return [str(s) for s in rep.GetPropertyValue('BlockSelectors')]
    if 'CompositeDataSetIndex' in props:
        indices = rep.GetPropertyValue('CompositeDataSetIndex')
        indices = [indices] if isinstance(indices, int) else indices
        return [f"//*[@cid='{i}']" for i in indices]
    return []


def chart_blocks(rep, source, port):
    """The data a chart representation shows, as (infos, labels):
        infos  - the data informations of the selected blocks, or of the whole output
        labels - None if the data is not composite, else {block label: hierarchy path of the
                 block, or None if rep doesn't show it}"""
    full = source.GetDataInformation(port).DataInformation
    if not full.IsCompositeDataSet():
        return [full], None
    selectors = block_selectors(rep)
    assembly = property_text(rep, 'Assembly') or 'Hierarchy'
    infos = [subset_info(source, port, s, assembly) for s in selectors]
    infos = [info for info in infos if info] or [full]
    hierarchy = full.GetHierarchy()
    if hierarchy is None:
        return infos, {}
    selected = ['']   # the start of every path: selectors of another assembly count as all
    if assembly == 'Hierarchy':
        selected = [hierarchy.GetNodePath(n) for n in hierarchy.SelectNodes(selectors or ['/'])]
    labels = {}
    for node in [0, *hierarchy.GetChildNodes(0, True)]:
        path = hierarchy.GetNodePath(node)
        label = hierarchy.GetAttributeOrDefault(node, 'label', hierarchy.GetNodeName(node))
        if labels.get(label) is None:
            shown = any(path == p or path.startswith(p + '/') for p in selected)
            labels[label] = path if shown else None
    return infos, labels


def y_ranges(series, source, port, infos, labels, attribute):
    """Yield (description, range or None) for the series on a y axis. Series of a block that the
    chart doesn't show draw nothing and are left out."""
    for s in series:
        name, label = split_block_suffix(s) if labels is not None else (s, None)
        if label is None:
            r = series_range(infos, attribute, s)
        elif label in labels:
            info = labels[label] and subset_info(source, port, labels[label])
            if not info:
                continue
            r = series_range([info], attribute, name)
        else:
            # A missing block of Plot Data Over Time, or an array name like 'p (bar)'
            missing = _PLOT_OVER_TIME_BLOCK.fullmatch(label)
            r = None if missing else series_range(infos, attribute, s)
            if r is None:
                continue
        yield f"series {s!r}", r


def x_ranges(series, rep, source, port, infos, labels, attribute):
    """Yield (description, range or None) for the x values of series: the X array or the
    index, of composite data only in the blocks of the series."""
    paths = {labels[label] for _, label in map(split_block_suffix, series)
             if label in (labels or {})}
    if paths:
        infos = [subset_info(source, port, path) for path in sorted(paths - {None})]
        infos = [info for info in infos if info]
        if not infos:
            return
    if 'UseIndexForXAxis' in rep.ListProperties() and rep.UseIndexForXAxis:
        yield "the point/row index", index_range(infos, attribute)
    else:
        name = property_text(rep, 'XArrayName')
        yield f"series {name!r}", series_range(infos, attribute, name)


def plot_axis_range_at(view, axis, label, t):
    """The range of what a chart view draws against axis at time t, or None. label starts the
    warnings about series without a range."""
    ranges = []
    for rep, source, port in drawn_representations(view):
        props = rep.ListProperties()
        if 'SeriesVisibility' not in props:
            continue
        corners = rep.SeriesPlotCorner if 'SeriesPlotCorner' in props else []
        series = axis_series([str(s) for s in rep.SeriesVisibility], corners, axis)
        if not series:
            continue
        source.UpdatePipeline(t)
        infos, labels = chart_blocks(rep, source, port)
        attribute = property_text(rep, 'AttributeType')
        if axis in ('Left', 'Right'):
            found = y_ranges(series, source, port, infos, labels, attribute)
        else:
            found = x_ranges(series, rep, source, port, infos, labels, attribute)
        for what, r in found:
            if r is None:
                warn_once(f"{label}: {what} ({attribute or 'no attribute type'}) not found in "
                          f"the data of '{source_name(source)}'; ignored for the axis range")
            ranges.append(r)
    return union_of(ranges)


# -- Data ranges: --plot-data-range-all, --plot-data-range-grow, --plot-sym --

_PLOT_RANGE_NOTES = {
    'clipped': "log axis, but the data range reaches <= 0{frames}; lower bound clipped to "
               "max / 1000",
    'nonpositive': "log axis, but the data is all <= 0{frames}; {rest}",
    'degenerate': "the data range is a single value (min == max){frames}; {rest}"}


def finish_plot_range(lo, hi, sym, log):
    """Apply --plot-sym, clip to positive values on a log axis, add the margin. Returns the
    range or None, and a key of _PLOT_RANGE_NOTES or None."""
    if sym:
        lo, hi = apply_sym(lo, hi)
    note = None
    if log and lo <= 0:
        if hi <= 0:
            return None, 'nonpositive'
        lo, note = hi / 1000, 'clipped'
    if not lo < hi:
        return None, 'degenerate'
    return pad_range(lo, hi, log=log), note


def finish_plot_entries(entries, spec, log, label):
    """finish_plot_range for all entries, with a warning per kind of note."""
    finished, notes = [], Counter()
    for t, lo, hi in entries:
        r, note = finish_plot_range(lo, hi, spec['sym'], log)
        if r is not None:
            finished.append([t, *r])
        if note is not None:
            notes[note] += 1
    rest = "those frames skipped" if finished else "range left as in state"
    for note, count in notes.items():
        frames = "" if spec['mode'] == 'all' else f" in {count} frame(s)"
        warn(f"{label}: " + _PLOT_RANGE_NOTES[note].format(frames=frames, rest=rest))
    return finished


def compute_plot_ranges(specs, plots, times, at_time=None):
    """The ranges of the 'all' axes, [(set_range, (min, max)), ...], and the per-frame ranges of
    the 'grow' axes for apply_ranges, from the data at range_times(times, at_time)."""
    fixed, per_frame = [], []
    for (n, axis), spec in sorted(specs.items()):
        mode = spec['mode']
        if mode not in ('all', 'grow'):
            continue
        view, label = plots[n], f"plot {n} axis {axis}"
        entries = grow_entries(collect_entries(
            functools.partial(plot_axis_range_at, view, axis, label),
            range_times(times, at_time, mode), label))
        if mode == 'all':
            entries = entries[-1:]
        log = bool(getattr(view, axis + 'AxisLogScale', 0))
        entries = finish_plot_entries(entries, spec, log, label)
        set_range = functools.partial(set_axis_range, view, axis)
        if entries and mode == 'all':
            fixed.append((set_range, entries[0][1:]))
        elif entries:
            per_frame.append((set_range, entries))
    return fixed, per_frame


# ----------------------------------------------------------------
# Camera (--fit-camera, --fit-margin)
# ----------------------------------------------------------------

def vsub(a, b):
    return [a[0] - b[0], a[1] - b[1], a[2] - b[2]]


def vdot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def vscale(a, k):
    return [a[0] * k, a[1] * k, a[2] * k]


def vunit(a):
    return vscale(a, 1 / math.hypot(*a))


def vcross(a, b):
    return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]


def fit_camera(position, focal_point, view_up, view_angle, parallel, parallel_scale, aspect,
               bounds, margin_pct, mode):
    """Fit the camera to bounds [xmin, xmax, ymin, ymax, zmin, zmax], keeping the view direction
    and view up. aspect is width / height, margin_pct the margin on each side in percent of the
    view size. mode:
        'fit' - center on the bounds and move in or out until they just fit
        'out' - keep the focal point, and move out (parallel: widen the scale) only if the
                bounds don't fit
    Returns {'position', 'focal_point', 'parallel_scale'}."""
    fit = mode == 'fit'
    unchanged = {'position': list(position), 'focal_point': list(focal_point),
                 'parallel_scale': parallel_scale}

    # View coordinates: r right, u up, d into the scene
    to_focal = vsub(focal_point, position)
    distance = math.hypot(*to_focal)
    d = vunit(to_focal)
    up = vsub(view_up, vscale(d, vdot(view_up, d)))
    if vdot(up, up) < 1e-24:   # view up along the view direction: take any normal
        axis = min(range(3), key=lambda i: abs(d[i]))
        up = vsub([float(i == axis) for i in range(3)], vscale(d, d[axis]))
    u = vunit(up)
    r = vcross(d, u)

    center = [(lo + hi) / 2 for lo, hi in zip(bounds[0::2], bounds[1::2])] if fit else focal_point
    from_center = [vsub(corner, center)
                   for corner in itertools.product(bounds[0:2], bounds[2:4], bounds[4:6])]
    corners = [(vdot(v, r), vdot(v, u), vdot(v, d)) for v in from_center]

    usable = 1 - 2 * margin_pct / 100
    if parallel:
        needed = max(max(abs(x) / (aspect * usable), abs(y) / usable) for x, y, _ in corners)
        scale = needed if fit else max(parallel_scale, needed)
        # The distance doesn't change a parallel image, but the near plane clips corners closer
        # than about 0.001 of the far plane: give them a clearance of one bounds diagonal
        diagonal = math.dist(bounds[0::2], bounds[1::2])
        nearest = max(-z for _, _, z in corners)
        if distance < nearest + 0.05 * diagonal:
            new_distance = nearest + diagonal
        else:
            new_distance = distance
    else:
        half_height = math.tan(math.radians(view_angle) / 2) * usable
        needed = max(max(abs(x) / (half_height * aspect), abs(y) / half_height) - z
                     for x, y, z in corners)
        scale = parallel_scale
        new_distance = needed if fit else max(distance, needed)

    if not fit and new_distance == distance and scale == parallel_scale:
        return unchanged
    return {'position': vsub(center, vscale(d, new_distance)), 'focal_point': list(center),
            'parallel_scale': scale}


def transform_properties(rep):
    """The names of the transform properties of rep that are not the identity."""
    identity = {'Translation': [0.0] * 3, 'Position': [0.0] * 3, 'Scale': [1.0] * 3,
                'Orientation': [0.0] * 3,
                'UserTransform': [float(i % 5 == 0) for i in range(16)]}
    names = []
    for name in identity.keys() & rep.ListProperties():
        try:
            value = [float(v) for v in rep.GetPropertyValue(name)]
        except (TypeError, ValueError):
            continue
        if len(value) == len(identity[name]) and value != identity[name]:
            names.append(name)
    return sorted(names)


def collect_view_bounds(view, times):
    """The union of the data bounds of everything view draws at times, as [xmin, xmax, ymin,
    ymax, zmin, zmax], or None. Warns about representations with a transform, which the bounds
    don't include."""
    bounds = [None] * 3
    for rep, source, port in drawn_representations(view):
        has_bounds = False
        for t in times:
            source.UpdatePipeline(t)
            b = source.GetDataInformation(port).GetBounds()
            if b[0] <= b[1] and b[2] <= b[3] and b[4] <= b[5]:
                has_bounds = True
                bounds = [range_union(r, b[2 * i:2 * i + 2]) for i, r in enumerate(bounds)]
        transform = transform_properties(rep) if has_bounds else []
        if transform:
            warn(f"--fit-camera: the representation of '{source_name(source)}' has a "
                 f"non-identity transform ({', '.join(transform)}); the fit uses its "
                 f"untransformed data bounds, so it may be off")
    return None if None in bounds else [v for r in bounds for v in r]


def fit_cameras(views, times, mode, margin_pct):
    """The cameras of the render views, fitted to the data at times: [(view, camera), ...] for
    set_cameras. A view without usable bounds keeps its camera."""
    cameras = []
    for i, view in enumerate(views, 1):
        if not is_render_view(view):
            continue
        Render(view)   # updates ViewSize
        camera = {'position': list(view.CameraPosition),
                  'focal_point': list(view.CameraFocalPoint),
                  'parallel_scale': float(view.CameraParallelScale)}
        bounds = collect_view_bounds(view, times)
        label = f"--fit-camera: view {i} ({view.GetXMLName()})"
        if bounds is None:
            warn(f"{label}: nothing visible with valid bounds; camera unchanged")
        elif bounds[0::2] == bounds[1::2]:
            warn(f"{label}: the visible data is a single point; camera unchanged")
        else:
            width, height = view.ViewSize
            # ParaView draws views in 2D interaction mode in parallel projection
            parallel = bool(view.CameraParallelProjection) or view.InteractionMode == '2D'
            camera = fit_camera(**camera, view_up=list(view.CameraViewUp),
                                view_angle=float(view.CameraViewAngle), parallel=parallel,
                                aspect=width / height, bounds=bounds, margin_pct=margin_pct,
                                mode=mode)
        cameras.append((view, camera))
    return cameras


def set_cameras(cameras):
    """Apply the cameras of fit_cameras."""
    for view, camera in cameras:
        view.CameraPosition = camera['position']
        view.CameraFocalPoint = camera['focal_point']
        view.CameraParallelScale = camera['parallel_scale']
        Render(view)   # updates the clipping range


# ----------------------------------------------------------------
# Fonts (--font-scale)
# ----------------------------------------------------------------

def scale_font_size(size, factor):
    """size * factor, rounded half up, at least 1."""
    return max(1, math.floor(size * factor + 0.5))


def apply_font_scale(views, factor):
    """Multiply every *FontSize property of the views, their representations and the proxies
    these hold (axes grids, ...) by factor."""
    owners = [proxy for view in views for proxy in (view, *view.Representations)]
    held = [item for proxy in owners for prop in map(proxy.GetProperty, proxy.ListProperties())
            if isinstance(prop, servermanager.ProxyProperty)
            and not isinstance(prop, servermanager.InputProperty)
            for item in prop if item is not None]
    # By id, because a proxy can be held more than once
    for proxy in {p.GetGlobalIDAsString(): p for p in owners + held}.values():
        for name in proxy.ListProperties():
            size = proxy.GetPropertyValue(name) if name.endswith('FontSize') else None
            if isinstance(size, (int, float)):
                setattr(proxy, name, scale_font_size(size, factor))


# ----------------------------------------------------------------
# Settings from the data of the rendered frames
# ----------------------------------------------------------------

class FrameSettings:
    """The plot ranges, per-frame ranges and cameras from the data at the frame times, and at
    at_time for a screenshot outside them. Nothing is applied before apply()."""

    def __init__(self, args, views, colorbars, plots, plot_specs, times, at_time=None):
        per_frame = compute_colorbar_ranges(args, colorbars, times, at_time)
        self.plot_ranges, plots_per_frame = compute_plot_ranges(plot_specs, plots, times, at_time)
        self.per_frame = per_frame + plots_per_frame
        self.cameras = []
        if args.fit_camera:
            self.cameras = fit_cameras(views, range_times(times, at_time, 'all'),
                                       args.fit_camera, args.fit_margin)

    def apply(self):
        """Apply what is the same in all frames."""
        for set_range, (lo, hi) in self.plot_ranges:
            set_range(lo, hi)
        set_cameras(self.cameras)

    def apply_per_frame(self, t):
        """Apply the per-frame ranges at time t."""
        apply_ranges(self.per_frame, t)


# ----------------------------------------------------------------
# Command line
# ----------------------------------------------------------------

_PALETTE_ALIASES = {
    'gray': 'WarmGrayBackground',
    'grey': 'WarmGrayBackground',
    'warmgray': 'WarmGrayBackground',
    'warmgrey': 'WarmGrayBackground',
    'darkgray': 'DarkGrayBackground',
    'darkgrey': 'DarkGrayBackground',
    'neutralgray': 'NeutralGrayBackground',
    'neutralgrey': 'NeutralGrayBackground',
    'lightgray': 'LightGrayBackground',
    'lightgrey': 'LightGrayBackground',
    'white': 'WhiteBackground',
    'black': 'BlackBackground',
    'gradient': 'GradientBackground',
}

_PALETTE_CHOICES = [*dict.fromkeys(_PALETTE_ALIASES.values()), *_PALETTE_ALIASES]


def on_off(text):
    """True for 'on', False for 'off' (case-insensitive)."""
    if text.lower() not in ('on', 'off'):
        raise argparse.ArgumentTypeError(f"must be on or off, got {text!r}")
    return text.lower() == 'on'


class AppendFields(argparse.Action):
    """A repeatable option with one value per field. fields = [(name, type), ...]; the parsed
    option is a list of tuples."""

    def __init__(self, fields, **kwargs):
        super().__init__(nargs=len(fields), default=[], **kwargs)
        self.fields = fields

    def __call__(self, parser, namespace, values, option_string=None):
        item = []
        for (name, convert), text in zip(self.fields, values):
            try:
                item.append(convert(text))
            except argparse.ArgumentTypeError as e:
                raise argparse.ArgumentError(self, f"{name}: {e}")
            except ValueError:
                raise argparse.ArgumentError(
                    self, f"{name}: invalid {convert.__name__} value: {text!r}")
        setattr(namespace, self.dest, [*getattr(namespace, self.dest), tuple(item)])


def build_parser():
    """The options, described in the module docstring, which --help prints."""
    parser = argparse.ArgumentParser(
        usage="%(prog)s <statefile.pvsm|script.py> [options]   (--help prints the manual)")
    parser.format_help = lambda: __doc__.lstrip()
    add = parser.add_argument
    n, axis = ('N', int), ('AXIS', normalize_axis)   # for AppendFields
    add('statefile')

    # Data files
    add('-d', '--datadir')
    add('--restrict-to-datadir', action='store_true')
    add('-f', '--filenames')
    add('--keep-path', action='append', default=[])
    add('--allow-missing-data', action='store_true')
    add('--list-readers', action='store_true')

    # Outputs
    add('--save-image', '--si', action='store_true')
    add('--save-animation', '--sa', action='store_true')
    add('--save-extracts', '--se', action='store_true')
    add('--save-state', '--ss', action='store_true')
    add('-i', '--interact', action='store_true')
    add('-o', '--outputname', default='rendered')
    add('--suffix', action='store_true')

    # Layout, view and time
    add('--layout', default='1')
    add('--view', type=int, default=0)
    add('--time', type=float, default=math.inf)
    add('--interp-interval', type=float)
    add('--list-layouts', action='store_true')
    add('--list-views', action='store_true')

    # Size and style
    add('--size', nargs='+', type=int, default=[1920])
    add('--image-resolution', nargs='+', type=int, default=[0])
    add('--font-scale', type=float)
    add('--no-font-scaling', action='store_true')
    add('--palette', choices=_PALETTE_CHOICES, default='WarmGrayBackground')
    add('--output-palette', choices=_PALETTE_CHOICES)
    add('--transparent-background', action='store_true')

    # Camera
    add('--fit-camera', choices=['fit', 'out'])
    add('--fit-margin', type=float, default=5.0)

    # Screenshots and animations
    add('--image-format', choices=['png', 'bmp', 'jpg', 'jpeg', 'tif', 'tiff', 'vtk'],
        default='png')
    add('--animation-format', choices=['mp4', 'avi', 'png', 'jpg', 'jpeg', 'ogv', 'tif', 'tiff'],
        default='mp4')
    add('--framerate', type=int, default=30)
    add('--frame-start', type=int, default=0)
    add('--frame-end', type=int, default=-1)
    add('--frame-stride', type=int, default=1)
    add('--bitrate', type=int, default=0)
    add('--motion-factor', type=float, default=0.1)

    # Colorbars
    add('--cb-range', action=AppendFields, fields=[n, ('MIN', float), ('MAX', float)])
    add('--cb-data-range-all', nargs='+', type=int, default=[])
    add('--cb-data-range-clamp', nargs='+', type=int, default=[])
    add('--cb-data-range-grow', nargs='+', type=int, default=[])
    add('--cb-sym', nargs='+', type=int, default=[])
    add('--cb-share', nargs='+', type=int, action='append', default=[])
    add('--cb-colormap', action=AppendFields, fields=[n, ('NAME', str)])
    add('--cb-discretize', action=AppendFields, fields=[n, ('STEPS', int)])
    add('--cb-title', action=AppendFields, fields=[n, ('TEXT', normalize_title)])
    add('--list-colorbars', action='store_true')
    add('--list-colormaps', action='store_true')

    # Plots
    add('--plot-range', action=AppendFields, fields=[n, axis, ('MIN', float), ('MAX', float)])
    add('--plot-data-range-all', action=AppendFields, fields=[n, axis])
    add('--plot-data-range-grow', action=AppendFields, fields=[n, axis])
    add('--plot-auto', action=AppendFields, fields=[n, axis])
    add('--plot-sym', action=AppendFields, fields=[n, axis])
    add('--plot-log', action=AppendFields, fields=[n, axis, ('on|off', on_off)])
    add('--plot-title', action=AppendFields, fields=[n, ('TEXT', normalize_title)])
    add('--plot-axis-title', action=AppendFields, fields=[n, axis, ('TEXT', normalize_title)])
    add('--list-plots', action='store_true')
    return parser


def parse_args(argv=None):
    """Parse the command line and check the values that don't depend on the state."""
    parser = build_parser()
    args = parser.parse_args(argv)

    if len(args.size) > 2:
        parser.error("--size accepts 1 or 2 integers")
    if len(args.image_resolution) > 2:
        parser.error("--image-resolution accepts 1 or 2 integers")
    if args.interp_interval is not None and args.interp_interval < 0:
        parser.error("--interp-interval must be >= 0")
    if args.font_scale is not None and not 0 < args.font_scale < math.inf:
        parser.error(f"--font-scale must be a finite number > 0, got {args.font_scale:g}")
    if not 0 <= args.fit_margin < 50:
        parser.error(f"--fit-margin must be >= 0 and < 50, got {args.fit_margin:g}")
    if args.datadir and args.filenames:
        parser.error("--datadir and --filenames are mutually exclusive")
    if args.filenames:
        try:
            args.filenames = parse_filenames(args.filenames)
        except ValueError as e:
            parser.error(str(e))
    for flag, value in (('--size', min(args.size)), ('--framerate', args.framerate),
                        ('--motion-factor', args.motion_factor)):
        if not value > 0:
            parser.error(f"{flag} must be > 0, got {value:g}")
    for flag, items in (('--cb-range', args.cb_range), ('--plot-range', args.plot_range)):
        for *_, lo, hi in items:
            if not lo < hi:
                parser.error(f"{flag}: MIN must be less than MAX, got {lo:g} {hi:g}")
    for _, steps in args.cb_discretize:
        if steps < 2:
            parser.error(f"--cb-discretize: STEPS must be >= 2, got {steps}")

    args.statefile = abspath(args.statefile)
    args.datadir = abspath(args.datadir) if args.datadir else None
    args.palette = _PALETTE_ALIASES.get(args.palette, args.palette)
    args.output_palette = _PALETTE_ALIASES.get(args.output_palette, args.output_palette)
    return args


# ----------------------------------------------------------------
# Outputs
# ----------------------------------------------------------------

_VIDEO_FORMATS = {'mp4', 'avi', 'ogv'}

_OUTPUT_EXTENSIONS = {'.png', '.jpg', '.jpeg', '.bmp', '.tif', '.tiff', '.vtk',
                      '.mp4', '.avi', '.ogv', '.pvsm'}


def strip_output_extension(name):
    """Remove an output extension from name, but keep other dots (run_1.5)."""
    base, ext = os.path.splitext(name)
    return base if ext.lower() in _OUTPUT_EXTENSIONS else name


def estimate_mp4_bitrate(width, height, framerate=30, motion_factor=0.1,
                         min_bitrate=200e3, max_bitrate=50e6):
    """A video bitrate in bits per second, rounded to 0.1 Mbps. Typical motion factors: 0.05 for
    low, 0.1 for medium and 0.2 for high motion."""
    if min(width, height, framerate, motion_factor) <= 0:
        raise ValueError("width, height, framerate and motion_factor must be positive")
    bitrate = min(max(width * height * framerate * motion_factor, min_bitrate), max_bitrate)
    return int(round(bitrate / 1e6, 1) * 1e6)


def save_state(args, output):
    path = output + '.pvsm'
    if path == args.statefile:
        print("Skipped saving state. Source and destination are the same file:", path)
        return
    print("Saving state to:", path)
    SaveState(path)


def save_image(args, output, target, options):
    path = f"{output}.{args.image_format}"
    print("Saving screenshot to:", path)
    SaveScreenshot(path, target, TransparentBackground=args.transparent_background, **options)


def save_animation(args, output, target, options, frame_options):
    path = f"{output}.{args.animation_format}"
    width, height = options['ImageResolution']
    details = f"{width} x {height}, {args.framerate} fps"
    if args.animation_format in _VIDEO_FORMATS:
        bitrate = args.bitrate or estimate_mp4_bitrate(
            width, height, args.framerate, args.motion_factor)
        details += f", {bitrate / 1e6:.1f} Mbps"
        options = {**options, 'BitRate': bitrate}
    print(f"Saving animation ({details}): {path}")
    SaveAnimation(path, target, scene=GetAnimationScene(), SaveAllViews=args.view < 1,
                  **options, **frame_options)


def save_extracts(output, frame_options):
    path = output + '_extracts'
    print(f"Saving extracts: {path}")
    SaveExtracts(ExtractsOutputDirectory=path, **frame_options)


# ----------------------------------------------------------------
# Main
# ----------------------------------------------------------------

def main(argv=None):
    args = parse_args(argv)
    if paraview is None:
        raise SystemExit("error: run this script with pvbatch or pvpython")
    if not os.path.isfile(args.statefile):
        raise SystemExit(f"error: state file not found: {args.statefile}")
    version = GetParaViewVersion()
    version_warning = paraview_version_warning((version.major, version.minor))
    if version_warning:
        warn(version_warning)

    output = strip_output_extension(args.outputname)
    if args.suffix:
        output += datetime.datetime.now().strftime("_%Y%m%d_%H%M%S")
    output = abspath(output)

    # -- State, views and data files --

    if args.list_colormaps:
        print_colormaps()
    load_state(args)
    layout, views = select_views(args)
    check_readers(args, views)

    # -- Time steps, size and style --

    if args.interp_interval is not None:
        apply_interp_interval(args.interp_interval)
    if args.font_scale is not None:
        apply_font_scale(views, args.font_scale)
    target, resolution = set_size(args, layout, views)
    LoadPalette(args.palette)
    time, times, frame_window = select_frames(args)
    refresh_chart_representations(views, time)

    # -- Colorbars, plots and cameras --

    colorbars = dict(enumerate(enumerate_colorbars(views), 1))
    plots = dict(enumerate(enumerate_plots(views), 1))
    validate_colorbar_args(args, len(colorbars))
    plot_specs = build_plot_specs(args, len(plots))
    if args.list_colorbars:
        print_colorbars(colorbars)
    if args.list_plots:
        print_plots(plots)

    apply_colorbar_appearance(args, colorbars, views)
    apply_static_colorbar_ranges(args, colorbars)
    apply_plot_settings(plot_specs, plots, args.plot_title)

    compute_settings = functools.partial(
        FrameSettings, args, views, colorbars, plots, plot_specs, times)
    settings = image_settings = compute_settings()
    if args.save_image and time not in times:
        image_settings = compute_settings(at_time=time)
    settings.apply()

    # -- Outputs --

    options = {'ImageResolution': resolution,
               'FontScaling': "Do not scale fonts" if args.no_font_scaling
                              else "Scale fonts proportionally",
               'OverrideColorPalette': args.output_palette}
    frame_options = {'FrameRate': args.framerate, 'FrameStride': args.frame_stride,
                     'FrameWindow': frame_window}
    if args.save_state or args.save_image or args.save_animation:
        os.makedirs(dirname(output), exist_ok=True)

    if args.interact:
        print("Interacting with view. Press 'q' in viewer to continue ...")
        for view in views:
            Interact(view)

    if args.save_state:
        save_state(args, output)

    if args.save_image:
        if image_settings is not settings:
            image_settings.apply()
        image_settings.apply_per_frame(time)
        update_colorbar_data_ranges(views, time)
        save_image(args, output, target, options)

    if args.save_animation or args.save_extracts:
        if image_settings is not settings:
            settings.apply()
        with (tick_callback(functools.partial(update_colorbar_data_ranges, views)),
              tick_callback(settings.apply_per_frame)):
            if args.save_animation:
                save_animation(args, output, target, options, frame_options)
            if args.save_extracts:
                save_extracts(output, frame_options)


def run_file(path, name):
    """Run the script path as the module name and return the module. It stays in sys.modules,
    where cue scripts and programmable filters find its names."""
    module = types.ModuleType(name)
    module.__file__ = path
    sys.modules[name] = module
    with open(path, 'rb') as f:   # compile() handles the encoding and a BOM
        exec(compile(f.read(), path, 'exec'), module.__dict__)
    return module


def run_as_module():
    """Run main() from a copy of this script loaded as the module 'pvrender'. ParaView runs the
    scripts of programmable sources and filters in the __main__ namespace, where they can
    replace any name, also builtins like max."""
    run_file(__file__, 'pvrender').main()


if __name__ == '__main__':
    run_as_module()
