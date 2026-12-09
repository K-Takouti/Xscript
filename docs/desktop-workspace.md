# Desktop experiment workspace

Launch with `python -m xscript.application.gui` (or `xscript-gui`) in an environment
with the GUI and QuTiP extras. The default launcher now opens the experiment
workspace. Existing callers of `run(definitions=...)` and `SimulationWindow`
retain the independent-model editor.

## Views

- **Experiment:** clickable timeline, stage list, add/duplicate/remove/reorder
  controls, and a switch between declared controls and saved results. Templates
  include drive, wait, matrix Hamiltonian and laser-driven atom.
- **Results:** embedded observable plots, compact timeline and inspection-time
  slider. Select a stage and use “Inspect selected step” to focus it.
- **Step focus:** incoming state, physical controls and outgoing state together.
  Scalar Rabi controls expose amplitude and phase. Boundary summaries include
  populations and coherence; full boundary states and run evidence are available
  on demand. They are simulated states, not intermediate physical measurements.
- **Compare:** choose preserved reference/candidate runs, select a common stage,
  and inspect overlays, numerical differences and changed inputs. Different
  representations require an explicit observable mapping. Different incoming
  states require deliberate opt-in; time grids must match.

Selection and inspection time are shared across views. Setup, initial preparation,
shared resources and numerical settings are edited through separate dialogs.
Common scalar values use typed fields; model, solver, state kind and species use
selectors. Matrices, explicit mappings and advanced resource structure use literal
parameter data editors; those editors never evaluate executable expressions.

## Editing and running

Physical edits create a new experiment revision. Edits are applied explicitly or
when moving to another stage/view or starting a run; invalid entries are reported.
Stage controls override inherited values locally. “Resources” allows adding,
renaming or removing shared identities; deleting a referenced resource is rejected.
Changing a declared frame does not automatically transform the Hamiltonian.

The selected saved run stays available after edits. Affected draft stages are
marked stale, and displayed states retain their producing run identity. “Use as
new draft” copies the selected run's definition and preparation while preserving
that run. “Pin reference” selects it for comparison.

“Reuse unchanged stages” uses the backend's checked checkpoint continuation;
it never substitutes populations for the physical state. A changed initial state
or upstream dependency prevents reuse. Numerical settings can apply to one stage
or explicitly all stages. The experiment itself supplies stage times.

Calculations, loading and comparison run through the existing background process
controller. Progress is aggregated across stages. Cancellation does not publish an
incomplete experiment bundle, and earlier saved runs remain intact. Window close
requests cancellation and waits for worker shutdown before destroying the window.

## Saved data

Each completed run is stored in a unique temporary workspace directory. The GUI
retains these cached bundles on close, but temporary storage is not permanent.
Use “Save run” to copy the bundle into a new folder under a chosen destination.
Existing folders are never overwritten. “Open run” validates a bundle and creates
an independent cached snapshot before inspecting it. Opening a run does not
replace the current draft; use “Use as new draft” explicitly.

The workspace uses `ExperimentDefinition`, `run_experiment`, `resume_experiment`,
`compare_experiments` and the portable bundle APIs used in notebooks. Native
quantum objects stay in the worker process; the display receives arrays and
metadata. See [the workflow guide](experiment-workflows.md) for the scientific API.

This GUI supports the backend's sequential quantum scope. Concurrent stage
editing, general measurement/backaction, experimental-data fitting and custom
backend integration remain outside this version. Adding or removing arbitrary
parameter keys uses the advanced literal-data editor; specialized matrix and
resource editors can be improved later.

Implementation was reviewed statically and syntax-parsed. No tests or GUI launch
were performed, following the user's existing no-tests instruction; interactive
and numerical validation remain outstanding.
