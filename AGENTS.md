# Project goals and working principles

## Purpose

This project is a master's-thesis project intended primarily for research groups.

Working project description:

> A workspace for modelling atomic quantum experiments, inspecting their evolution
> step by step, and testing how well the underlying assumptions explain
> experimental results.

The intended contribution is accessible, useful, extensible scientific software:
a coherent workflow for building, inspecting, comparing, and reproducing small
atomic quantum experiments. New physical models or numerical solvers are not
required to justify that software contribution. Scientific claims must be backed
by evidence within the supported scope.

## Scope and priorities

- Start with one platform, one species, a small number of qubits, and a small
  family of reference experiments. The specific choices remain open.
- Build common experiment infrastructure and reusable steps. Avoid expanding the
  thesis into detailed modelling of every part of an apparatus.
- Reuse established scientific libraries where appropriate. Do not rewrite an
  existing solver or atomic-data package merely to make it part of this project.
- Design modest boundaries between experiment descriptions, physical models,
  numerical execution, and presentation. Leave room for later backends without
  building a general public API, plugin platform, or distributed execution system
  in advance of a demonstrated need.
- Treat the priorities in `TODO.md` as the planning reference. Distinguish the
  thesis workflow from longer-term scientific checks and scaling ambitions.
- The broad automatic validation framework is a longer-term goal. Basic
  correctness, reference checks, and appropriate convergence evidence remain
  necessary for the cases presented in the thesis.

## Physical continuity is essential

- A visual step boundary must not silently reset the system or discard the
  information needed by later supported steps.
- Preserve the relevant quantum state, including coherence and correlations,
  together with any retained motion, classical state, and noise history required
  by the chosen model. Explicitly document unsupported degrees of freedom.
- Make basis, frame, units, timing, and state-representation compatibility clear.
  A model change that needs an unsupported conversion must be rejected or require
  an explicit, documented mapping. Record approximations and information loss.
- Represent timing explicitly. Supported simultaneous controls must participate
  in compatible joint evolution; unsupported overlaps must be identified rather
  than silently executed as sequential operations.
- Inspection checkpoints do not themselves perform physical measurements.
  Measurement operations must have explicit outcome and backaction semantics
  within the supported model.

## Recommended design direction

Use a shared setup with explicit step dependencies and scoped customization:

- **Setup:** the species, selected levels, nominal geometry, apparatus, shared
  calibrations, and available control channels for an experiment.
- **Evolving state:** physical information carried forward through the sequence.
  Positions or device conditions that physically change during the experiment
  belong here or in the time-dependent controls, as appropriate.
- **Step:** a reusable operation with a selected model, declared setup resources,
  timing, controls, and visible local additions or overrides.
- **Execution settings:** the numerical backend, tolerances, truncation choices,
  sampling, and other numerical settings, distinguished from physical controls.

A step must not silently mutate the shared setup or other steps. Resolve and
record the effective configuration for each run. These are conceptual boundaries,
not instructions to introduce particular classes, frameworks, or a broad API.

## Interface principles

- Make setup accessible through an experiment-level action or dedicated view;
  avoid permanently occupying substantial workspace with rarely edited setup.
- Support experiment overview, results overview, and focused step inspection as
  views of the same experiment. Preserve selection and time context across views.
- Use a timeline to communicate order, duration, concurrent controls, and
  checkpoints. Offer control-oriented or result-oriented detail as needed.
- In step focus, let users inspect inputs, the model and relevant physical
  controls, and outputs together. Allow easy insertion and compatible replacement
  of reusable blocks.
- Keep numerical settings available on demand. Do not confuse these with the
  physical controls that researchers need while adjusting an experiment.
- Support model and run comparisons without overwriting reference results.
- The GUI and notebook workflows should share the same experiment description
  and scientific execution path. Preserve a route for custom research models.

## Reproducibility and scientific claims

- Separate an editable experiment from saved runs. Keep saved results tied to
  the exact setup, models, assumptions, parameters, initial conditions, numerical
  settings, and relevant data that produced them.
- Editing an input must make affected outputs visibly stale. An old result may
  remain visible as a labelled reference, but must not appear to describe the
  changed experiment.
- Distinguish consistency checks, numerical verification, approximation
  comparisons, and agreement with experimental measurements. A successful solver
  run is not evidence that the physical model explains an experiment.
- Report checks as performed, failed, untested, or inapplicable with supporting
  evidence. Do not claim checks that were not run.
- Distinguish fitted data from independent validation data, and simulated
  internal quantities from experimentally observed quantities.

## Working with the project

- Follow the user's current request and explicitly stated boundaries. A
  brainstorming or documentation task does not authorize implementation changes.
- Do not infer the implementation state from this file or `TODO.md`. The initial
  planning documents were written without inspecting the implementation.
- Organize new tasks in `TODO.md` by program area and priority. Preserve completed
  work and existing decisions; mark proposals and unresolved choices clearly.
- Do not let future work drift toward commercial product requirements, universal
  simulation, or unnecessary infrastructure unless the user changes the scope.
- Evaluate external libraries by scientific fit, representations, maintenance,
  and license. A named candidate is not an integration commitment.

