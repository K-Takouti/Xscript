# Project roadmap

Planning baseline: 8 December 2026.

Non-GUI implementation audit: 9 December 2026. The audit below reconciles the
brainstorming roadmap with the current working tree, including uncommitted work.
Unchecked broad goals may be partially implemented; use the evidence and correction
queue below before treating an item as entirely missing. GUI implementation and
GUI tests were excluded and are deferred by the user's current priority.

## Project direction

> A workspace for modelling atomic quantum experiments, inspecting their evolution
> step by step, and testing how well the underlying assumptions explain
> experimental results.

The immediate purpose is a master's-thesis project for research groups. Build
common, accessible, scientifically credible experiment software using established
libraries. Start with one platform, one species, a small number of qubits, and a
limited experiment family. Keep the software extensible without attempting every
physical model, every backend, or a general public API now.

The durable goals and agent guidance are recorded in `AGENTS.md`.

## Priority guide

| Priority | Meaning |
| --- | --- |
| P0 — Foundations | Resolve the conceptual boundaries and protect physical correctness before expanding features. |
| P1 — Thesis workflow | Deliver and evaluate a coherent, reproducible small-system workflow. |
| P2 — Scientific extensions | Broaden diagnostics, model assessment, data comparison, and integrations after the core workflow works. |
| P3 — Outlook | Enable future scale and delegation to external tools as concrete needs emerge. |

The order expresses dependencies and importance, not a calendar or a promise to
implement every item during the thesis. The GUI direction below was accepted on
8 December 2026. Other architectural recommendations remain proposals to resolve
through concrete experiments. Scientific execution already uses QuTiP and the
classical Verlet/midpoint family; ARC is already integrated for atomic properties.
The audit makes no assessment of GUI technology or implementation.

## Implementation update — 9 December 2026

The requested non-GUI architecture now has an implementation for sequential,
finite-dimensional Markovian quantum experiments. **No tests were added or run**
for these changes, at the user's request. Static review and Python 3.9 syntax
parsing were performed; the earlier 178-test result below predates these changes
and must not be used as evidence for the new implementation.

| Requested correction | Implementation | Remaining limits |
| --- | --- | --- |
| Protect physical provenance | Automatic recipe snapshots in `physical_provenance`; constant native solver generators captured; opaque/time-dependent physics explicitly marked incomplete. | Arbitrary Python callbacks are not reconstructable from raw archives. |
| Shared setup and stage resources | Immutable portable `ExperimentDefinition` / `ExperimentStage`, stable resource IDs, explicit bindings, scoped overrides, resolved per-run values. | Supported recipes are two-level, laser-driven Rb85/Rb87, and finite matrix Hamiltonians. Persistent motion and hardware reconfiguration are deferred. |
| State and time coordination | Contiguous absolute-time evolution, full ket/density transfer, basis/frame/subsystem declarations, explicit source-checked isometric maps. | No automatic lossy conversion, overlapping stage scheduler, classical/quantum coupling, or hidden noise memory. |
| Physical continuation checkpoints | Separate `QuantumCheckpoint` format with complete state, representation, time and metadata; safe NPZ persistence and fresh-solver continuation. | This restores physical state, not integrator internals. Sampled measurement/backaction remains deferred. |
| Versions, dependencies, reruns and comparison | Content-hashed revisions, conservative downstream invalidation, verified unchanged-prefix reuse, portable run bundles, reruns and observable comparisons with stage-input checks. | Common time grids required. Matrix/different-representation observable equivalence is explicitly declared by the caller. Numerical outcomes across library versions are not guaranteed identical. |

Implementation entry points:

- `src/xscript/physics/experiments/definition.py`: portable definitions and revisions.
- `src/xscript/physics/experiments/workflow.py`: execution, continuation and comparison.
- `src/xscript/physics/experiments/workflow_io.py`: complete saved bundles and loading.
- `src/xscript/runtime/backends/qutip/checkpoints.py`: physical states and conversions.
- `src/xscript/runtime/simulations/provenance.py`: protected evidence and limitations.
- `docs/experiment-workflows.md`: API, example and supported scope.

Next priority: scientific validation of connected stages and persistence when the
user authorizes tests. GUI work remains deferred. No existing test files were
changed as part of this implementation.

## Non-GUI audit: existing foundations (before implementation)

The current separation of physics, adapters, runtime, preparation, and recording
is useful and should be retained. The principal missing layer is coordination of
multiple physical stages into one reproducible experiment. A `PhysicalExperiment`
currently builds one model; a `PulseSequence` describes a drive within one model.
Neither is yet a general experiment-stage sequence.

| Area | Evidence in the current implementation | Remaining boundary |
| --- | --- | --- |
| Model / experiment / adapter separation | `physics/base_model.py:12–45`; `physics/experiments/runs.py:24–80` builds compositions once and adapts them separately. | Add stage coordination above these contracts; do not replace the solvers or invent another model registry. |
| Physical composition | `physics/experiments/laser_driven_atom.py:21–71` connects atom, transition, laser and attenuation, revalidating mutable devices. | No experiment-wide apparatus identity, resource bindings, scoped overrides, or dependency tracking. |
| Preparation and state | `runtime/simulations/implementations/qutip.py:117–154,288–336` copies preparation, evolves a native state, and returns it with absolute time. Classical preparation is also separate from integration. | A caller can manually transfer final state; stage ownership, representation compatibility, and continuation rules are not orchestrated. |
| Pulses and timing | `physics/experiments/pulses/envelopes.py:10–67` provides phased square pulses and Ramsey construction; overlapping pulses are explicitly rejected. The pulse recipe bounds integration steps separately from observation times. | One channel in one two-level model; no generic stage scheduler, multichannel composition, or physical measurement stage. |
| Backend extensibility | Generic QuTiP adapter/session, classical simulation family, shared runner; `tests/runtime/simulations/test_extensions.py` exercises a third family, three-level quantum physics and two-dimensional classical physics. | No need to start external-tool boundaries from scratch. Cross-family coupling and state conversion remain unsupported. |
| Run recording | `provenance.py` snapshots inputs and package versions; `archive.py` validates portable archives and defaults to refusing overwrite. Recording supports RAM/disk histories and selective loading. | Archives contain histories and metadata, not reconstructed experiments or restartable physical checkpoints. |
| Scientific evidence | `tests/physics/test_models.py`, `test_experiments.py`, `test_composition.py`, and `tests/runtime/simulations/test_integrators.py` cover analytic Rabi/decay, phase conventions, Ramsey, composition, and classical convergence. | Extend these references to connected stages, checkpoint reuse, model substitution and the eventual thesis case. |

Paths in this table are relative to `src/xscript/` unless prefixed with `tests/`.
Line references describe this audit snapshot and may move as development continues.

### Correction queue from the audit

Checked items below mean implemented within the scope above, not tested or scientifically validated.

#### P0-A — Preserve automatic scientific provenance

- [x] Keep automatically captured physical inputs separate from user annotations.
  In `physics/experiments/runs.py:66–74` and the pulse/laser recipes, a supplied
  `RunProvenance` replaces default physical provenance. A probe supplying only
  `RunProvenance(model="user label")` produced empty physical details. Custom
  annotations must not silently remove the model/configuration evidence needed
  to interpret the result.
- [x] Record the effective physics of a native-solver override, or explicitly
  label the run as not fully reproducible from its recorded model. In
  `runtime/simulations/implementations/qutip.py:306–317`, metadata captures solver
  options and `native_override`, but not the overriding Hamiltonian/collapse
  operators. A zero-drive model run with a supplied sigma-x Hamiltonian recorded
  nominal Rabi frequency zero while producing excited population about 0.708 at
  one second. The override is documented and intentional; the correction is to
  the evidence accompanying it, not to the solver's numerical behaviour.
- [x] Expose reproducibility limits for opaque inputs. `provenance.py:38–59`
  records arbitrary callables/objects as an unserialized Python reference; this
  does not capture closure values or recreate a custom device. Define supported
  serializable descriptions and identify unresolved dependencies explicitly.

#### P0-B — Add a minimal experiment definition and shared-resource rules

- [x] Build a non-GUI experiment description around existing physical compositions,
  preparation and run configs: shared resource identities, ordered stages, each
  stage's resource references/model/controls, and selected observables.
- [ ] Resolve a stable per-run setup snapshot. Define local override precedence,
  shared calibration changes, and physical changes that persist into later stages.
  Existing frozen dataclasses can contain mutable devices; freezing the outer
  object alone is not the experiment-wide snapshot guarantee.
- [x] Keep existing model-specific validation and explicit units/conventions;
  add cross-stage checks where the current composition checks do not apply.

#### P0-C — Coordinate state and time across supported stages

- [x] Reuse the full final native state and explicit start time already provided
  by the runtime. Never restart every stage from a default ground state or from
  its recorded populations.
- [x] Define a small state-transfer contract: subsystem/basis identity and order,
  reference frame, units, absolute time, retained motion and supported noise
  assumptions. Equal matrix dimensions alone do not establish compatibility.
- [x] Reject unsupported representation changes or require an explicit conversion
  with recorded information loss. Initially support one compatible simulation
  family; defer general classical/quantum coupling and arbitrary conversions.
- [x] Keep single-channel overlap rejection as a supported limitation. Add
  simultaneous evolution only with a defined combined physical model; do not
  implement overlapping blocks by sequentially applying independent runs.
- [ ] Add scientific regressions comparing a split sequence with continuous
  evolution, including a phase-sensitive case, and checking that inserting an
  inspection checkpoint leaves subsequent observables unchanged.

#### P1-A — Distinguish observations, physical checkpoints, and measurements

- [x] Give selected stage boundaries a physical-state snapshot with time and
  representation information. `recorder.py` disk checkpoints commit recorded
  array prefixes; they do not automatically retain all state needed to continue.
  Custom quantities can already record state arrays, but no general restoration
  contract exists.
- [ ] Define deliberate terminal readout for the reference experiment. Current
  observable expectations are useful observations, not sampled measurement
  outcomes or a measurement/backaction operation. Defer conditional mid-sequence
  measurement until it has an explicit supported physical model.

#### P1-B — Add reproducible experiment versions and scientific comparisons

- [x] Build experiment/run identity, parent/reference relationships, and dependency
  invalidation above existing result/archive storage. Preserve old run files;
  compute which outputs become stale after an upstream change independently of GUI.
- [x] Save a reconstructable description for the supported experiment family and
  provide a controlled rerun path. `load_run` intentionally returns histories and
  metadata; it neither recreates the model nor resumes integration.
- [x] Implement a non-GUI model-comparison operation using compatible common
  observables and an explicit list of changed inputs/assumptions. Compare one
  meaningful alternative model, reusing an upstream state only when valid.
- [ ] Keep general automatic validation and uncertainty propagation in P2.
  Existing reference tests already provide a baseline; extend their evidence to
  the chosen end-to-end thesis workflow instead of replacing them.

### Verification of the original audit (before implementation)

- Non-GUI suite: **178 passed, 4 deselected**, Python 3.11.15, QuTiP 5.3.1,
  ARC 3.10.2. Used the existing `arc_p311` environment; installed nothing.
- Command: `PYTHONPATH=src MPLCONFIGDIR=/tmp/xscript-audit-mpl /home/k-takouti/miniconda3/envs/arc_p311/bin/python -m pytest -q tests/physics tests/runtime/simulations tests/runtime/execution/test_worker.py tests/tools -k 'not gui and not recipe_imports_do_not_load_optional_runtimes'`.
- GUI tests embedded in otherwise scientific test modules were deselected; GUI
  launcher tests and the application test directory were not run.
- Two direct numerical/metadata probes confirmed the provenance limitations in
  P0-A. These are architecture gaps despite the existing suite passing.
- This audit changed the roadmap only. Existing implementation changes in the
  working tree were left intact. No experimental-data validation was performed.

## GUI implementation update — 9 December 2026

The default desktop launcher now opens the experiment workspace. The earlier
model editor remains available to callers supplying explicit model definitions.

Implemented: experiment/results/step-focus views, comparison, clickable timelines,
embedded plots, shared step/time/run selection, setup and numerical dialogs,
resource bindings and local overrides, step templates and editing, preserved run
history, stale-result labels, verified checkpoint reuse, and bundle open/save.
Physical controls include scalar Rabi amplitude/phase; advanced matrices and
resource mappings use literal-data editors. The GUI delegates execution and
comparison to the existing scientific workflow APIs through background workers.

Scope remains sequential quantum experiments. Concurrent tracks and arbitrary
measurement stages await backend support. GUI controls do not imply those features
are available. Specialized graphical array/resource editors remain future work.

No tests or application launch were performed, carrying forward the user's request.
Static review, syntax parsing and whitespace checks are the only verification of
this update. Historical test results below do not validate the new GUI.

See `docs/desktop-workspace.md` for the workflow and launch command.

## Agreed GUI direction

The accepted design below now has an implementation for the supported sequential
quantum workflow. It remains untested; concurrent controls require backend support.

Design agreement is distinct from implementation completion: the related P1
tasks remain unchecked until their implementation and verification are assessed.

Use one experiment workspace with three primary views and comparison available
from both the overall experiment and an individual step:

| View | Agreed behaviour |
| --- | --- |
| Experiment overview | Give the sequence timeline most of the workspace, with step summaries, durations, concurrent operations, and checkpoints. Expand physical control details on demand. |
| Results overview | Give plots and observables most of the workspace, linked to a compact timeline. Allow movement from a result to the relevant stage and time. |
| Step focus | Show the incoming state or observables, chosen model and assumptions, relevant physical controls, and outgoing results together so the researcher can adjust and inspect one stage. |
| Comparison | Compare a preserved reference with a candidate using aligned plots or side-by-side views and an explicit account of changed inputs, models, assumptions, and settings. |

- Access setup through an experiment-level action opening a dedicated view or
  drawer. Avoid a permanently expanded setup panel; show a compact summary only
  where useful and the relevant subset when inspecting a step.
- Preserve the selected experiment, step, time, and run when switching views.
  All views operate on the same experiment description.
- Allow control-oriented and result-oriented overview detail. In step focus,
  keep relevant physical controls and results visible together.
- Distinguish physical controls, such as pulse amplitude and phase, from numerical
  execution settings. Keep solver settings on demand, with a compact run action
  and status available.
- Make reusable operations easy to insert and allow compatible model changes
  within a step. Explain requirements that a replacement does not satisfy.
- Preserve saved reference runs. After edits, mark affected outputs as needing
  recalculation and identify any old results still shown as references.
- Keep equations and detailed state information available through deeper
  inspection. Distinguish simulated internal quantities from measured data.

The researcher should be able to notice an unexpected result, locate its stage
on the timeline, inspect the step's input and output, preserve a reference, change
a parameter or model, and compare the consequences without losing context.

## Workflow to demonstrate

A researcher chooses a reference experiment and defines or reuses its setup.
They assemble a sequence from reusable physical steps, select suitable models,
and run it with stated numerical settings. They inspect the overall evolution,
then focus on a step to compare its input, controls, assumptions, and output.
They preserve the original run, change a parameter or model, and compare the
resulting observables. When measurements are available, they compare predicted
readout with those data and record which checks support their conclusions.

Evaluate this workflow with a few researchers using concrete experiments or
troublesome results. Look for useful scientific decisions, repeated use, and
reduced effort; collect evidence beyond a favourable reaction to a demonstration.

## P0 — Foundations

### Scope and reference experiment

- [ ] Choose the first platform, species, supported degrees of freedom, and small
  system size. Document the physical regimes and combinations initially supported.
- [ ] Choose one experiment family and a concrete scientific question for the
  thesis demonstration. A preparation–pulse–wait–pulse–readout sequence is a
  candidate, not a decided platform or model.
- [ ] Identify a trusted reference calculation and, if available, an appropriate
  experimental dataset. State what can be demonstrated without measured data.
- [ ] Define success in terms of reproducible assembly, inspection, a meaningful
  model or parameter comparison, and scientific verification within that scope.

### Shared setup and step responsibilities

- [ ] Extend the existing model/adapter/config/preparation separation to shared
  setup and experiment stages (P0-B/C above); preserve the working runtime boundaries.
- [ ] Evaluate the recommended hybrid: define apparatus once per experiment;
  steps explicitly refer to the resources they use and expose their relevant
  subset. Avoid both copied apparatus definitions and unrestricted hidden access
  to a mutable global setup.
- [ ] Define scoped local additions and overrides. Show inherited and overridden
  values and their origin; a local change must not silently affect sibling steps.
- [ ] Distinguish ordinary step controls, such as a pulse phase, from an override
  of a shared calibration. Record the resolved values used during a run.
- [ ] Distinguish nominal setup geometry from physical changes during execution.
  Transport or other persistent changes must affect later steps through the
  evolving state or explicit time-dependent controls.
- [ ] Define the minimum agreement between supported steps: required resources
  and input state, model and assumptions, time interval, output state and
  observables, and any retained or discarded information.

### State continuity, timing, and checkpoints — critical

- [ ] Coordinate cross-stage transfer of the full state already returned by the
  quantum runtime. Preserve coherence and correlations within the supported model;
  add the compatibility rules and regressions in P0-C.
- [ ] Carry relevant motion, classical variables, and noise memory when retained
  by the model. State limitations explicitly; do not promise every noise regime.
- [ ] Preserve the intended noise realization across steps where appropriate;
  avoid unintended resampling at every block boundary.
- [ ] Define units, basis ordering, reference frames, phase conventions, absolute
  and relative timing, and state dimensions at connections.
- [ ] Check compatibility when connecting or replacing blocks. Require explicit
  mappings for supported representation changes; reject unsupported ones and
  report information lost through reduction or truncation.
- [ ] Represent overlapping controls on a shared timeline and evolve compatible
  simultaneous interactions together. Clearly reject overlap cases outside the
  initial supported scope.
- [ ] Define inspection checkpoints that preserve the supported evolving state.
  Treat actual measurements as explicit physical operations with their own
  supported backaction and outcome handling.
- [ ] Allow downstream reuse of a checkpoint only when its state, model context,
  and noise history remain compatible. Recompute from an earlier point when a
  replacement model needs information that the checkpoint does not contain.

### Minimal scientific verification

- [ ] Check dimensions, units, supported connections, timing, and model inputs.
- [ ] Extend the existing analytic quantum references and classical convergence
  checks to the connected experiment and chosen thesis case.
- [ ] Include a coherence-sensitive sequence and appropriate continuity checks,
  so a plausible population plot alone cannot conceal a broken state handoff.
- [ ] Separate numerical completion from physical validation in result labels.
  The comprehensive automatic checking system is a P2 goal.

## P1 — Thesis workflow

### Reusable experiment blocks and model choices

- [ ] Provide a small, well-defined catalogue of operations suitable for the
  reference experiment, such as preparation, pulse, waiting, and detection.
- [ ] Make blocks easy to insert, duplicate, configure, and replace with compatible
  alternatives. Show unmet requirements before running.
- [ ] Distinguish an operation's physical purpose from its selected mathematical
  model and the numerical backend used to evaluate that model.
- [ ] Demonstrate a meaningful alternative model for a supported step, with
  visible assumptions and comparable observables.
- [ ] Separate reusable templates from configured instances. Editing an instance
  must not silently change its template or other uses of that template.
- [ ] Preserve a straightforward extension route for custom research models.
  Static calculators may supply model parameters without becoming artificial
  time-evolution steps.

### Setup interface

Implemented in the desktop workspace; interactive verification remains deferred.
Checked items below indicate implementation, not test coverage.

The following interface and comparison tasks implement the agreed GUI direction
above; detailed layout and technology choices remain open.

- [x] Provide an experiment-level Setup action opening a dedicated view or drawer.
  Keep only a compact summary in the main workspace when useful.
- [ ] Let each experiment retain its own setup and allow deliberate reuse of a
  setup template. Avoid a permanently expanded setup sidebar.
- [x] In step inspection, show the setup resources actually used, along with
  relevant inherited values and explicit local additions or overrides.

### Experiment overview, results overview, and step focus

- [ ] Provide an experiment overview with a sequence timeline, clear durations,
  concurrent tracks, checkpoints, and compact step summaries.
- [x] Let users choose control-oriented or result-oriented overview detail.
  Physical pulse detail should expand when useful rather than always consuming
  the workspace.
- [x] Provide a results overview in which plots have most of the space and a
  compact timeline links observations to stages and times.
- [x] Let selecting a result or timeline location open the relevant step in
  focus, preserving the selected run and inspection time.
- [x] Provide step focus with input, selected model and assumptions, relevant
  physical controls, output, and useful plots visible together.
- [x] Preserve selected step, time, and run when moving between these views.
- [x] Keep solver and execution settings in an on-demand panel; retain a compact
  run action and status. Distinguish these settings from physical pulse controls.
- [ ] Expose equations and detailed state information through deeper inspection;
  make meaningful observables the default. Label simulated internal quantities
  and experimental measurements distinctly.

### Model and run comparisons

- [x] Duplicate an experiment/run configuration, change one assumption or
  parameter, and retain the reference run unchanged.
- [x] Compare reference and candidate through overlays or side-by-side plots,
  with an explicit summary of changed models, inputs, and settings.
- [x] Make comparison accessible from both overall results and step focus,
  retaining the reference/candidate selection when changing views.
- [x] Use the same upstream state for a step-level model comparison when valid.
  Explain mappings or restrictions when representations differ.
- [x] Compare common physical observables rather than assuming raw state entries
  from different bases or models can be compared directly.
- [x] After edits, mark affected outputs as stale. Retain old runs as labelled
  references and make their experiment revision clear.

### Reproducibility and shared GUI/notebook workflow

- [x] Define a single experiment description used by the GUI and notebook/script
  workflows. Avoid separate scientific logic in the two interfaces.
- [ ] Save each run with its resolved setup, model identity/version and assumptions,
  initial state, controls, timing, physical parameters, units and conventions,
  observables, solver/backend version and settings, and relevant random seeds.
- [ ] Retain relevant calibration and measurement data, or stable references to
  versioned data, together with the result and verification evidence.
- [ ] Keep saved run records stable while allowing new edited experiment versions.
- [ ] Demonstrate reproducible rerunning and comparison through both interactive
  and programmatic use, including a small parameter sweep where useful.
- [ ] Provide suitable export of results, figures, and the configuration needed
  to understand the thesis demonstration and reproduce it.

### Research evaluation

- [ ] Walk a few researchers through the workflow using real questions and, where
  available, their own examples. Record obstacles and missing capabilities.
- [ ] Evaluate whether they can assemble a sequence, explain the active model,
  inspect a problematic step, and reproduce or compare results.
- [ ] Document scientific limitations, usable cases, and evidence supporting the
  thesis claims. Broad industry deployment remains outside current scope.

## P2 — Scientific extensions

### Explicit checks and evidence

- [ ] Expand consistency checks for units, conventions, resources, and interfaces.
- [ ] Automate numerical tolerance, basis-cutoff, and other convergence studies
  where meaningful; retain the settings and evidence behind conclusions.
- [ ] Compare simplified and more detailed models across parameter ranges. State
  the observable, discrepancy metric, and tested regime of each conclusion.
- [ ] Import experimental datasets, predict the measured readout, and compare
  observables with uncertainty and detection effects accounted for.
- [ ] Distinguish parameter fitting from validation on independent data.
- [ ] Record explicit statuses such as performed/passed, failed, untested, and
  inapplicable. Support statements including "Numerical convergence checked",
  "Approximation compared over this range", "Parameters fitted to this dataset",
  and "Experimental agreement not yet tested", only when supported by evidence.
- [ ] Keep assumptions and applicability conditions inspectable. Do not label an
  entire experiment physically correct merely because its solver completed.

### Sensitivity and interpretation

- [ ] Support systematic exploration of relevant parameters such as detuning,
  temperature, and noise strength for supported models.
- [ ] Trace how changes introduced in earlier stages alter later observables.
- [ ] Add suitable phase/coherence-sensitive diagnostics alongside populations.
- [ ] Explore uncertainty propagation and ways to distinguish competing models
  using additional measurements, within the supported physical scope.

### External scientific libraries

QuTiP and ARC are existing optional integrations. The other tools are candidates
with different roles, not committed dependencies or universally interchangeable
backends. Extend existing integrations for P1 before broadening this catalogue.

| Candidate | Potential role | Planning status |
| --- | --- | --- |
| [QuTiP](https://qutip.org/docs/latest/) | Quantum dynamics and numerical solvers | Already integrated through a generic adapter and native solver session; retain and extend for the reference experiment. |
| [ARC](https://arc-alkali-rydberg-calculator.readthedocs.io/en/latest/) | Atomic properties and interaction calculations | Already integrated through the atomic backend, with Rb85/Rb87 species support; validate the inputs needed by the chosen thesis case. |
| [Pulser](https://pulser.readthedocs.io/en/stable/) | Neutral-atom pulse sequences and emulation | Evaluate if the initial platform or later extension needs it. |
| [TrICal](https://docs.openquantumdesign.org/open-quantum-design-trical/index.html) | Trapped-ion descriptions and Hamiltonian construction | Evaluate if trapped-ion physics is selected. |
| [Qruise](https://www.qruise.com/products/qruise-ml) | Reference for modelling, calibration, and comparison workflows | Study relevant ideas; do not assume reusable code or integration rights. |

- [ ] Assess scientific suitability, assumptions, state representations, supported
  operations, maintenance, licensing, and reproducibility for each chosen tool.
- [ ] Use a suitable existing execution path for the first demonstration;
  integrate additional tools only when they serve a concrete experiment or comparison.
- [ ] Use small adapters where required to translate models, units, states, and
  results. Keep unsupported combinations explicit.
- [ ] Record upstream versions and appropriate scientific citations. Reuse rather
  than reimplement established functionality.

## P3 — Outlook: growth and external execution

- [ ] Keep physical models separable from numerical execution so suitable
  calculations can later be delegated to other programs or specialized backends.
- [ ] When a second execution backend is justified, use that real integration to
  refine the minimal boundary instead of designing a speculative universal API.
- [ ] Consider capability descriptions for supported models, state formats,
  observables, noise, and timing. Require scientific compatibility before routing
  a calculation to another backend.
- [ ] Explore larger systems and approximate methods only for supported regimes,
  with documented accuracy and resource limits. Do not promise arbitrary exact
  many-body simulation.
- [ ] Consider external/local/remote execution, job status, cancellation, and data
  exchange when an actual workflow needs them. Preserve run provenance across
  program boundaries.
- [ ] Extend species, devices, models, and degrees of freedom incrementally as
  research use cases justify them.
- [ ] Revisit advanced model conversions, noise memory, motion, and richer
  apparatus modelling as explicitly scoped extensions.

## Open decisions for the next discussion

- [ ] Which platform, species, and experiment should anchor the thesis?
- [ ] Is the first evaluated workflow sequence design, explanation of an existing
  result, or a deliberately small combination of both?
- [ ] Which two model descriptions offer a useful, achievable first comparison?
- [ ] Which setup changes are local configuration choices, and which represent
  physical changes that persist into subsequent stages?
- [ ] Which observables and input/output views are necessary for the first
  experiment, and which can wait?
- [ ] Which reference results, measured data, and researcher collaborators are
  available for evaluating the workflow?
- [ ] Select GUI technology after settling the workflow and thesis constraints.
  Python is the working direction for the scientific layer; this roadmap does
  not select a GUI framework or require a public API.

