"""
Generate test fixtures for test_pvrender.py.

Run under pvbatch:

    pvbatch test/make_fixtures.py OUT_DIR

OUT_DIR is deleted and recreated. Everything is generated with paraview.simple
(no hand-edited XML):

  data_adaptive/       radial_wave.pvd + radial_wave/*.vtp with non-uniform time
                       steps 10*(i/20)**2, i = 0..20, plus probe_points.csv
  data_partial/        same .pvd/.vtp as data_adaptive, no CSV
  data_missing_step/   like data_adaptive, without radial_wave_0_7.vtp
  data_big/            the repo radial wave scaled x3 (Transform), same time steps
                       0..10 step 0.5, plus probe_points.csv (unscaled copy)
  data_small/          the same, scaled x0.3
  interp_state.pvsm    PVD -> TemporalInterpolator (interval 0), colored by
                       z-Displacement [m] with a scalar bar; CSV (repo
                       test/data) -> TableToPoints; PVD reader suppressed in
                       the time keeper
  interp_state_unsuppressed.pvsm   same pipeline, without the suppression
  static_state.pvsm    XMLPolyDataReader(test/data/radial_wave/radial_wave_0_5.vtp)
                       in one render view, colored by z-Displacement [m];
                       no time steps; layout 600 x 900
  scaled_rep_state.pvsm  like static_state.pvsm, with the representation's
                       Scale = [2, 1, 1]
  view_2d_state.pvsm   like static_state.pvsm, with the view in InteractionMode '2D',
                       CameraParallelProjection 0 and CameraParallelScale 0.3 (data cut off)
  sequence_state.pvsm  like static_state.pvsm (static data, no time steps), with the
                       animation scene in PlayMode 'Sequence', StartTime 0, EndTime 1,
                       NumberOfFrames 10
  chart_state.pvsm     one line chart: PVD (test/data) -> PlotOverLine with a visible
                       series; CSV (test/data) -> TableToPoints shown (Visibility 1)
                       but with no series selected
  right_axis_state.pvsm  one line chart: XMLPolyDataReader (the static_state data) ->
                       PlotOverLine along the diagonal (-0.5,-0.5,0)..(0.5,0.5,0), two
                       visible series: z-Displacement [m] on corner 0 (left axis) and
                       arc_length (0 .. sqrt 2) on corner 1 (right axis)
  stats_chart_state.pvsm  one quartile chart: PVD (test/data) -> PlotDataOverTime with
                       no selection (statistics block only), series z-Displacement [m]
  blocks_chart_state.pvsm  two quartile charts of PVD -> PlotOverLine (2 points) ->
                       PlotDataOverTime per point (blocks id=0, id=1): plot 1 selects both
                       blocks but shows only id=0; plot 2 selects only id=0
  data_components/     vector3.pvd, vector2.pvd, scalar.pvd: a point array V with 3, 2 and 1
                       components at times 0, 1, 2; scalar has no V at time 1
  component_state.pvsm  vector3 colored by component 2 (Z) of V
  scalar_component_state.pvsm  scalar, its lookup table still selecting component 2
  missing_component_state.pvsm, missing_component_direct_state.pvsm  vector2, its lookup
                       table still selecting component 2; the second with
                       InterpolateScalarsBeforeMapping off
  magnitude_state.pvsm  vector3 colored by the magnitude of V
  same_name_state.pvsm  three render views, each with a source colored by an array V:
                       point data by the magnitude; vector3 by Z, with a separate color map;
                       cell data (constant 7) of a source that also has point data V
  shared_colorbar_state.pvsm  three render views side by side, three colorbars: PVD
                       (test/data) colored by z-Displacement [m]; a Calculator's point
                       array W = 3 z + 1; a Calculator's cell array named like the first
                       one, constant 10, so colorbars 1 and 3 use one lookup table
  programmable_state.pvsm  Sphere (radius 0.5) -> ProgrammableFilter with time steps
                       0, 1, 2 and a point array S = z (1 + t), colored by S with a scalar
                       bar; the ranges of S are +-0.5, +-1, +-1.5
  radial_wave_state.py, blocks_chart_state.py, programmable_state.py  the states of the
                       same name as ParaView exports them to Python; the first is the repo's
                       test/radial_wave_state.pvsm with the data in test/data
  image_extractor_state.pvsm  test/radial_wave_state.pvsm with a PNG extractor on its 3D view
"""

import os
import shutil
import sys

from paraview import smstate
from paraview.simple import *

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")
SRC_PVD = os.path.join(DATA, "radial_wave.pvd")
SRC_CSV = os.path.join(DATA, "probe_points.csv")
ARRAY = "z-Displacement [m]"

N_STEPS = 21
ADAPTIVE_TIMES = [10 * (i / 20) ** 2 for i in range(N_STEPS)]
SOURCE_TIMES = [0.5 * i for i in range(N_STEPS)]

# ProgrammableFilter scripts that relabel the 21 source steps (0, 0.5, ..., 10)
# with the non-uniform ADAPTIVE_TIMES; step i stays step i.
_INFO_SCRIPT = f"""
from vtkmodules.vtkCommonExecutionModel import vtkStreamingDemandDrivenPipeline as sddp
times = {ADAPTIVE_TIMES!r}
info = self.GetOutputInformation(0)
info.Set(sddp.TIME_STEPS(), times, len(times))
info.Set(sddp.TIME_RANGE(), [times[0], times[-1]], 2)
"""

_UPDATE_SCRIPT = f"""
from vtkmodules.vtkCommonExecutionModel import vtkStreamingDemandDrivenPipeline as sddp
times = {ADAPTIVE_TIMES!r}
src_times = {SOURCE_TIMES!r}
out_info = self.GetOutputInformation(0)
t = out_info.Get(sddp.UPDATE_TIME_STEP()) if out_info.Has(sddp.UPDATE_TIME_STEP()) else times[-1]
i = 0
for k in range(len(times)):  # nearest step (builtin min is shadowed here)
    if abs(times[k] - t) < abs(times[i] - t):
        i = k
self.GetInputInformation(0, 0).Set(sddp.UPDATE_TIME_STEP(), src_times[i])
"""

_COPY_SCRIPT = """
self.GetOutput().ShallowCopy(self.GetInput())
"""


def make_adaptive_data(out_dir):
    """Write data_adaptive/: the radial wave relabelled with non-uniform time steps."""
    d = os.path.join(out_dir, "data_adaptive")
    os.makedirs(d)
    reader = PVDReader(FileName=SRC_PVD)
    relabel = ProgrammableFilter(Input=reader)
    relabel.OutputDataSetType = "Same as Input"
    relabel.Script = _COPY_SCRIPT
    relabel.RequestInformationScript = _INFO_SCRIPT
    relabel.RequestUpdateExtentScript = _UPDATE_SCRIPT
    SaveData(os.path.join(d, "radial_wave.pvd"), proxy=relabel, WriteTimeSteps=1)
    shutil.copy(SRC_CSV, d)
    Delete(relabel)
    Delete(reader)

    # A failing ProgrammableFilter script only logs; pvbatch would still exit 0.
    check = PVDReader(FileName=os.path.join(d, "radial_wave.pvd"))
    times = list(check.TimestepValues)
    Delete(check)
    # (no any()/abs(): the paraview.simple star import shadows them with VTK numpy versions)
    ok = len(times) == N_STEPS
    for a, b in zip(times, ADAPTIVE_TIMES):
        if not -1e-9 < a - b < 1e-9:
            ok = False
    if not ok:
        raise SystemExit(f"make_fixtures: unexpected time steps in data_adaptive: {times}")
    return d


def make_scaled_data(out_dir, name, factor):
    """Write <name>/: the repo radial wave scaled by factor, same time steps."""
    d = os.path.join(out_dir, name)
    os.makedirs(d)
    reader = PVDReader(FileName=SRC_PVD)
    scaled = Transform(Input=reader)
    scaled.Transform = "Transform"
    scaled.Transform.Scale = [factor, factor, factor]
    SaveData(os.path.join(d, "radial_wave.pvd"), proxy=scaled, WriteTimeSteps=1)
    shutil.copy(SRC_CSV, d)
    Delete(scaled)
    Delete(reader)

    check = PVDReader(FileName=os.path.join(d, "radial_wave.pvd"))
    times = list(check.TimestepValues)
    check.UpdatePipeline(times[-1])
    xmax = check.GetDataInformation().GetBounds()[1]
    Delete(check)
    ok = len(times) == N_STEPS and -1e-6 < xmax - 0.5 * factor < 1e-6
    for a, b in zip(times, SOURCE_TIMES):
        if not -1e-9 < a - b < 1e-9:
            ok = False
    if not ok:
        raise SystemExit(f"make_fixtures: unexpected {name}: times {times}, x max {xmax}")


def make_data_variants(out_dir, adaptive):
    partial = os.path.join(out_dir, "data_partial")
    shutil.copytree(adaptive, partial)
    os.remove(os.path.join(partial, "probe_points.csv"))

    missing = os.path.join(out_dir, "data_missing_step")
    shutil.copytree(adaptive, missing)
    os.remove(os.path.join(missing, "radial_wave", "radial_wave_0_7.vtp"))


def save_python_state(out_dir, name):
    """Write the current state as ParaView's GUI saves it as a .py file."""
    with open(os.path.join(out_dir, name), "w", encoding="utf-8") as f:
        f.write(smstate.get_state())


def new_render_layout(size):
    view = CreateRenderView()
    layout = CreateLayout("Layout #1")
    AssignViewToLayout(view=view, layout=layout, hint=0)
    layout.SetSize(*size)
    SetActiveView(view)
    return view, layout


def make_interp_states(out_dir, adaptive):
    view, _ = new_render_layout((800, 600))

    pvd = PVDReader(registrationName="radial_wave.pvd",
                    FileName=os.path.join(adaptive, "radial_wave.pvd"))
    interp = TemporalInterpolator(registrationName="TemporalInterpolator1", Input=pvd)
    interp.DiscreteTimeStepInterval = 0.0
    rep = Show(interp, view)
    ColorBy(rep, ("POINTS", ARRAY))
    rep.RescaleTransferFunctionToDataRange(True, False)
    rep.SetScalarBarVisibility(view, True)

    csv = CSVReader(registrationName="probe_points.csv", FileName=[SRC_CSV])
    points = TableToPoints(registrationName="TableToPoints1", Input=csv)
    points.XColumn = "x"
    points.YColumn = "y"
    points.ZColumn = "z"
    Show(points, view)

    view.ResetCamera(False)

    tk = GetTimeKeeper()
    tk.SuppressedTimeSources = [pvd]
    SaveState(os.path.join(out_dir, "interp_state.pvsm"))

    tk.SuppressedTimeSources = []
    SaveState(os.path.join(out_dir, "interp_state_unsuppressed.pvsm"))


def make_static_state(out_dir, name="static_state.pvsm", scale=None, sequence_frames=None,
                      parallel_scale_2d=None):
    view, _ = new_render_layout((600, 900))
    reader = XMLPolyDataReader(
        registrationName="radial_wave_0_5.vtp",
        FileName=[os.path.join(DATA, "radial_wave", "radial_wave_0_5.vtp")])
    reader.TimeArray = "None"  # ignore the TimeValue field: no time steps at all
    rep = Show(reader, view)
    ColorBy(rep, ("POINTS", ARRAY))
    rep.RescaleTransferFunctionToDataRange(True, False)
    rep.SetScalarBarVisibility(view, True)
    if scale is not None:
        rep.Scale = scale
    view.ResetCamera(False)
    if parallel_scale_2d is not None:
        view.InteractionMode = "2D"  # drawn in parallel projection
        view.CameraParallelProjection = 0
        view.CameraParallelScale = parallel_scale_2d
    if sequence_frames is not None:
        scene = GetAnimationScene()
        scene.PlayMode = "Sequence"
        scene.StartTime = 0.0
        scene.EndTime = 1.0
        scene.NumberOfFrames = sequence_frames
    SaveState(os.path.join(out_dir, name))


def make_chart_state(out_dir):
    """One line chart: PVD -> PlotOverLine draws a series; CSV -> TableToPoints is shown
    (Visibility 1) but with no series selected, so it draws nothing."""
    view = CreateView("XYChartView")
    layout = CreateLayout("Layout #1")
    AssignViewToLayout(view=view, layout=layout, hint=0)
    layout.SetSize(800, 600)
    SetActiveView(view)

    pvd = PVDReader(registrationName="radial_wave.pvd", FileName=SRC_PVD)
    line = PlotOverLine(registrationName="PlotOverLine1", Input=pvd)
    line_rep = Show(line, view)
    line_rep.SeriesVisibility = [ARRAY]

    csv = CSVReader(registrationName="probe_points.csv", FileName=[SRC_CSV])
    points = TableToPoints(registrationName="TableToPoints1", Input=csv)
    points.XColumn = "x"
    points.YColumn = "y"
    points.ZColumn = "z"
    points_rep = Show(points, view)
    points_rep.SeriesVisibility = []
    SaveState(os.path.join(out_dir, "chart_state.pvsm"))


def make_right_axis_state(out_dir):
    """Line chart with one series on the left axis and one on the right axis."""
    view = CreateView("XYChartView")
    layout = CreateLayout("Layout #1")
    AssignViewToLayout(view=view, layout=layout, hint=0)
    layout.SetSize(800, 600)
    SetActiveView(view)

    reader = XMLPolyDataReader(
        registrationName="radial_wave_0_5.vtp",
        FileName=[os.path.join(DATA, "radial_wave", "radial_wave_0_5.vtp")])
    reader.TimeArray = "None"
    line = PlotOverLine(registrationName="PlotOverLine1", Input=reader)
    line.Point1 = [-0.5, -0.5, 0.0]
    line.Point2 = [0.5, 0.5, 0.0]
    rep = Show(line, view)
    rep.SeriesVisibility = [ARRAY, "arc_length"]
    rep.SeriesPlotCorner = ["arc_length", "1"]  # vtkChart corner 1 = bottom-right
    SaveState(os.path.join(out_dir, "right_axis_state.pvsm"))


def make_stats_chart_state(out_dir):
    """Plot Data Over Time without a selection: the output holds only the statistics
    block (row arrays min(...), max(...), avg(...), ...), and the series is the plain
    array name."""
    view = CreateView("QuartileChartView")
    layout = CreateLayout("Layout #1")
    AssignViewToLayout(view=view, layout=layout, hint=0)
    layout.SetSize(800, 600)
    SetActiveView(view)

    pvd = PVDReader(registrationName="radial_wave.pvd", FileName=SRC_PVD)
    over_time = PlotDataOverTime(registrationName="PlotDataOverTime1", Input=pvd)
    rep = Show(over_time, view)
    rep.SeriesVisibility = [ARRAY]
    SaveState(os.path.join(out_dir, "stats_chart_state.pvsm"))


def make_blocks_chart_state(out_dir):
    """Two quartile charts of Plot Data Over Time per point (no statistics): the input is
    a 2-point PlotOverLine, so the output has blocks id=0 (corner point) and id=1 (center)
    with different ranges.
      plot 1: both blocks selected, only the id=0 series visible (plus a stale
              '(stats)' series, as GUI states keep after turning statistics off)
      plot 2: only block id=0 selected, series of id=0 and id=1 visible"""
    layout = CreateLayout("Layout #1")
    layout.SplitHorizontal(0, 0.5)
    layout.SetSize(800, 400)

    pvd = PVDReader(registrationName="radial_wave.pvd", FileName=SRC_PVD)
    two = PlotOverLine(registrationName="TwoPoints", Input=pvd)
    two.Point1 = [-0.5, -0.5, 0.0]
    two.Point2 = [0.0, 0.0, 0.0]
    two.Resolution = 1
    over_time = PlotDataOverTime(registrationName="PlotDataOverTime1", Input=two)
    over_time.OnlyReportSelectionStatistics = 0

    for hint, blocks, visible in (
            (1, [0, 1], [f"{ARRAY} (id=0)", f"{ARRAY} (stats)"]),
            (2, [0], [f"{ARRAY} (id=0)", f"{ARRAY} (id=1)"])):
        view = CreateView("QuartileChartView")
        AssignViewToLayout(view=view, layout=layout, hint=hint)
        rep = Show(over_time, view)
        if 'BlockSelectors' in rep.ListProperties():
            rep.BlockSelectors = [f"/Root/id{i}" for i in blocks]
        else:   # ParaView 6.0: composite indices, the root is 0
            rep.CompositeDataSetIndex = [i + 1 for i in blocks]
        rep.SeriesVisibility = visible
    SaveState(os.path.join(out_dir, "blocks_chart_state.pvsm"))
    save_python_state(out_dir, "blocks_chart_state.py")


def make_component_series(out_dir, name, steps):
    """Write name.pvd: at time t = i the point array V has the tuples steps[i] (two points),
    or the data has no V at all where steps[i] is None."""
    import vtk
    entries = []
    for t, tuples in enumerate(steps):
        points, verts = vtk.vtkPoints(), vtk.vtkCellArray()
        for i in range(2):
            points.InsertNextPoint(i, 0, 0)
            verts.InsertNextCell(1)
            verts.InsertCellPoint(i)
        poly = vtk.vtkPolyData()
        poly.SetPoints(points)
        poly.SetVerts(verts)
        if tuples is not None:
            array = vtk.vtkDoubleArray()
            array.SetName("V")
            array.SetNumberOfComponents(len(tuples[0]))
            for values in tuples:
                array.InsertNextTuple(values)
            poly.GetPointData().AddArray(array)
        writer = vtk.vtkXMLPolyDataWriter()
        writer.SetFileName(os.path.join(out_dir, f"{name}_{t}.vtp"))
        writer.SetInputData(poly)
        writer.Write()
        entries.append(f'<DataSet timestep="{t}" file="{name}_{t}.vtp"/>')
    path = os.path.join(out_dir, name + ".pvd")
    with open(path, "w", encoding="utf-8") as f:
        f.write('<?xml version="1.0"?>\n<VTKFile type="Collection" version="0.1">\n<Collection>\n'
                + "\n".join(entries) + "\n</Collection>\n</VTKFile>\n")
    return path


def make_component_states(out_dir):
    """One source each, colored by an array V at times 0, 1, 2. The components a colorbar
    should not show are +-100, so a wrong component stands out. (Do not put sources that lack
    the selected component next to others in one view: ParaView 6.2 can crash on it.)"""
    data = os.path.join(out_dir, "data_components")
    os.makedirs(data)
    vector3 = make_component_series(data, "vector3", [
        [(-100, -100, z0), (100, 100, z1)] for z0, z1 in ((-2, 1), (-1, 3), (-5, 2))])
    vector2 = make_component_series(data, "vector2", [
        [(-100, y0), (100, y1)] for y0, y1 in ((-7, 0), (-3, 4), (0, 3))])
    scalar = make_component_series(data, "scalar", [[(-1,), (0,)], None, [(-8,), (6,)]])

    for name, path, mode, interpolate in (
            ("component_state.pvsm", vector3, "Component", 1),
            ("scalar_component_state.pvsm", scalar, "Component", 1),
            ("missing_component_state.pvsm", vector2, "Component", 1),
            ("missing_component_direct_state.pvsm", vector2, "Component", 0),
            ("magnitude_state.pvsm", vector3, "Magnitude", 1)):
        ResetSession()
        view, _ = new_render_layout((600, 600))
        source = PVDReader(registrationName=os.path.basename(path), FileName=path)
        rep = Show(source, view)
        ColorBy(rep, ("POINTS", "V"))
        rep.InterpolateScalarsBeforeMapping = interpolate
        rep.SetScalarBarVisibility(view, True)
        lut = GetColorTransferFunction("V")
        lut.VectorMode = mode
        lut.VectorComponent = 2
        GetAnimationScene().PlayMode = "Snap To TimeSteps"
        view.ResetCamera(False)
        SaveState(os.path.join(out_dir, name))


def make_same_name_state(out_dir):
    """Three render views with one colorbar each, all of arrays named V. Views 1 and 3 use the
    color map of the name V, view 2 a separate one. The source of view 3 also has point data
    V = 1000, which is not shown."""
    data = os.path.join(out_dir, "data_components")
    first = make_component_series(data, "first", [
        [(3 * k, 4 * k, 0), (6 * k, 8 * k, 0)] for k in (1, 2, 3)])
    layout = CreateLayout("Layout #1")
    layout.SplitHorizontal(0, 1 / 3)
    layout.SplitHorizontal(2, 0.5)
    layout.SetSize(1200, 400)

    readers = [PVDReader(registrationName=os.path.basename(path), FileName=path)
               for path in (first, os.path.join(data, "vector3.pvd"))]
    points = Calculator(registrationName="CalculatorPoints", Input=readers[0])
    points.ResultArrayName = "V"
    points.Function = "1000"
    cells = Calculator(registrationName="CalculatorCells", Input=points)
    cells.AttributeType = "Cell Data"
    cells.ResultArrayName = "V"
    cells.Function = "7"

    for hint, source, color, separate in ((1, readers[0], ("POINTS", "V"), False),
                                          (5, readers[1], ("POINTS", "V", "Z"), True),
                                          (6, cells, ("CELLS", "V"), False)):
        view = CreateView("RenderView")
        AssignViewToLayout(view=view, layout=layout, hint=hint)
        rep = Show(source, view)
        ColorBy(rep, color, separate)
        rep.SetScalarBarVisibility(view, True)
        view.ResetCamera(False)
    GetAnimationScene().UpdateAnimationUsingDataTimeSteps()
    SaveState(os.path.join(out_dir, "same_name_state.pvsm"))


def make_shared_colorbar_state(out_dir):
    """Three render views with one colorbar each, in this order: point data ARRAY, point
    data 'W', and cell data named ARRAY (which shares the lookup table of the first)."""
    layout = CreateLayout("Layout #1")
    layout.SplitHorizontal(0, 1 / 3)
    layout.SplitHorizontal(2, 0.5)
    layout.SetSize(1200, 400)

    pvd = PVDReader(registrationName="radial_wave.pvd", FileName=SRC_PVD)
    w = Calculator(registrationName="CalculatorW", Input=pvd)
    w.ResultArrayName = "W"
    w.Function = f'3*"{ARRAY}" + 1'
    cells = Calculator(registrationName="CalculatorCells", Input=pvd)
    cells.AttributeType = "Cell Data"
    cells.ResultArrayName = ARRAY
    cells.Function = "10"

    for hint, source, assoc, array in ((1, pvd, "POINTS", ARRAY), (5, w, "POINTS", "W"),
                                       (6, cells, "CELLS", ARRAY)):
        view = CreateView("RenderView")
        AssignViewToLayout(view=view, layout=layout, hint=hint)
        rep = Show(source, view)
        ColorBy(rep, (assoc, array))
        rep.SetScalarBarVisibility(view, True)
        view.ResetCamera(False)
    GetAnimationScene().UpdateAnimationUsingDataTimeSteps()
    SaveState(os.path.join(out_dir, "shared_colorbar_state.pvsm"))


def make_programmable_state(out_dir):
    """A ProgrammableFilter with several time steps. ParaView runs its scripts in __main__,
    where they replace builtins like max by functions of the same name. The script also
    replaces two names pvrender uses, as any 'global' name of a script could."""
    view, _ = new_render_layout((300, 300))
    source = ProgrammableFilter(registrationName="Programmable", Input=Sphere())
    source.RequestInformationScript = """
from vtkmodules.vtkCommonExecutionModel import vtkStreamingDemandDrivenPipeline as sddp
info = self.GetOutputInformation(0)
info.Set(sddp.TIME_STEPS(), [0.0, 1.0, 2.0], 3)
info.Set(sddp.TIME_RANGE(), [0.0, 2.0], 2)
"""
    source.Script = """
from vtkmodules.vtkCommonExecutionModel import vtkStreamingDemandDrivenPipeline as sddp
info = self.GetOutputInformation(0)
t = info.Get(sddp.UPDATE_TIME_STEP()) if info.Has(sddp.UPDATE_TIME_STEP()) else 0.0
output.ShallowCopy(inputs[0].VTKObject)
output.PointData.append(inputs[0].Points[:, 2] * (1 + t), "S")
global json, math
json = math = None
"""
    rep = Show(source, view)
    ColorBy(rep, ("POINTS", "S"))
    rep.SetScalarBarVisibility(view, True)
    view.ResetCamera(False)
    GetAnimationScene().UpdateAnimationUsingDataTimeSteps()
    SaveState(os.path.join(out_dir, "programmable_state.pvsm"))
    save_python_state(out_dir, "programmable_state.py")


def main():
    out_dir = os.path.abspath(sys.argv[1])
    if os.path.exists(out_dir):
        shutil.rmtree(out_dir)
    os.makedirs(out_dir)

    adaptive = make_adaptive_data(out_dir)
    make_data_variants(out_dir, adaptive)
    make_scaled_data(out_dir, "data_big", 3.0)
    make_scaled_data(out_dir, "data_small", 0.3)

    make_interp_states(out_dir, adaptive)
    ResetSession()
    make_static_state(out_dir)
    ResetSession()
    make_static_state(out_dir, "scaled_rep_state.pvsm", scale=[2, 1, 1])
    ResetSession()
    make_static_state(out_dir, "view_2d_state.pvsm", parallel_scale_2d=0.3)
    ResetSession()
    make_static_state(out_dir, "sequence_state.pvsm", sequence_frames=10)
    ResetSession()
    make_chart_state(out_dir)
    ResetSession()
    make_right_axis_state(out_dir)
    ResetSession()
    make_stats_chart_state(out_dir)
    ResetSession()
    make_blocks_chart_state(out_dir)
    make_component_states(out_dir)
    ResetSession()
    make_same_name_state(out_dir)
    ResetSession()
    make_shared_colorbar_state(out_dir)
    ResetSession()
    make_programmable_state(out_dir)
    ResetSession()
    LoadState(os.path.join(HERE, "radial_wave_state.pvsm"), data_directory=DATA)
    SetActiveSource(None)  # not one of the session before the reset
    save_python_state(out_dir, "radial_wave_state.py")
    extractor = CreateExtractor("PNG", GetRenderViews()[0])
    extractor.Writer.ImageResolution = [320, 240]
    SaveState(os.path.join(out_dir, "image_extractor_state.pvsm"))


main()
