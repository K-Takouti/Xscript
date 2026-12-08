# Source guide

The implementation is divided by responsibility:

```text
xscript/
├── physics/
│   ├── atoms/                 Atomic data, species and quantum-number objects
│   │   └── backends/           Atomic-property interfaces and ARC integration
│   ├── devices/               Lasers, magnetic coils, optical tweezers and MOTs
│   ├── models/                Physical equations and their solver translations
│   ├── experiments/           Physical compositions and scientific run recipes
│   ├── constants.py           Physical constants
│   ├── units.py               Unit conversions
│   ├── conventions.py         Physical sign conventions
│   └── base_model.py          Model, experiment and adapter contracts
├── runtime/
│   ├── simulations/           Run configuration, preparation, recording and archives
│   │   └── implementations/   Classical integration and quantum run orchestration
│   ├── backends/qutip/        Native QuTiP inputs, adapters and solver sessions
│   └── execution/             Background process jobs and cancellation
├── application/
│   └── gui/                   Desktop widgets, binding, presentation and recipes
└── tools/                     General numerical, plotting and file helpers
```

## Where to add code

- A new atom or an atomic calculation provider goes in `physics/atoms`.
- A new instrument or physical field profile goes in `physics/devices`.
- A physical equation or approximation goes in `physics/models`. Model-specific
  solver translations stay alongside the equations they translate.
- A composition of physical objects or a reusable scientific experiment goes in
  `physics/experiments`. It returns scientific results without GUI or worker logic.
- A new simulation family goes in `runtime/simulations/implementations`. Shared
  run control and storage stay in `runtime/simulations`.
- An external numerical solver integration goes in `runtime/backends`.
- Scheduling arbitrary functions in processes belongs in `runtime/execution`.
- A widget, display rule or GUI controller belongs in `application/gui`. Its
  `recipes.py` connects scientific experiments to the desktop interface.
- A helper that has no knowledge of atoms, devices or experiments belongs in
  `tools`. Examples include fitting, plotting and signal processing.

Physics and runtime code never import the application. Runtime code may use the
generic physical model/adapter contracts, but never imports particular atoms,
devices, physical models or experiments. Shared run control and storage never
import concrete simulation implementations. Physics adapters and experiment
recipes may use runtime interfaces to connect equations to numerical execution.
Tools remain independent of physical models; scans can use runtime workers.

Tests follow the same areas under `tests/physics`, `tests/runtime`,
`tests/application` and `tests/tools`. Teaching examples remain grouped by their
purpose under `examples`: simulations, background execution, devices and tools.

## Compatibility files

The old root-level `atoms`, `devices`, `backends`, `simulations`, `execution` and
`gui` directories, plus `constants.py` and `convert.py`, contain forwarding code
only. They preserve established imports and old pickle references. Change the
canonical implementation, never a compatibility file. Leaf module aliases refer
to the same objects, so backend registries and class identities are not duplicated.
Package facades delegate exports without eagerly importing optional GUI/solver
runtimes. Both `python -m xscript.gui` and the preferred
`python -m xscript.application.gui` launch the same application.
