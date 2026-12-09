"""Experiment overview, results, step focus and comparisons sharing one draft."""
from __future__ import annotations

from copy import deepcopy
from pathlib import Path
import pprint
import tempfile
from uuid import uuid4
from functools import wraps

import numpy as np
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QTabWidget, QComboBox, QTableWidget, QTableWidgetItem, QHeaderView,
    QAbstractItemView, QSplitter, QPlainTextEdit, QScrollArea, QProgressBar,
    QCheckBox, QFileDialog, QInputDialog, QDialog, QSlider,
)

from xscript.physics.experiments import ExperimentDefinition, ExperimentStage
from xscript.physics.experiments.definition import _pack
from .controller import RunController
from .theme import apply_workbench_theme
from .workspace_jobs import default_experiment, workspace_job
from .workspace_widgets import EditDialog, ScientificPlot, ValueForm, state_summary


def _button(text, callback, layout):
    button = QPushButton(text)
    button.clicked.connect(callback)
    layout.addWidget(button)
    return button


def _readonly():
    widget = QPlainTextEdit()
    widget.setReadOnly(True)
    return widget


def _guard_action(function):
    @wraps(function)
    def invoke(self, *args, **kwargs):
        try:
            return function(self, *args, **kwargs)
        except Exception as error:
            self._error(str(error))
    return invoke


def _same_initial(left, right):
    return (_pack(left['representation']) == _pack(right['representation'])
            and left['time_s'] == right['time_s']
            and np.array_equal(left['state'], right['state']))


class ExperimentWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle('Xscript — Experiment workspace')
        self.resize(1350, 900)
        self.setMinimumSize(980, 680)
        apply_workbench_theme(self)
        self.definition, self.initial = default_experiment()
        self.selected_step = self.definition.stages[0].step_id
        self.selected_time = self.initial['time_s']
        self.runs = {}
        self.cache = Path(tempfile.mkdtemp(prefix='xscript-workspace-'))
        self._refreshing = False
        self._closing = False
        self._focus_form = None
        self._focus_original = None
        self._focus_id = None
        self._comparison = None
        self.controller = RunController(self)
        self.controller.started.connect(self._started)
        self.controller.progress.connect(self._progress)
        self.controller.succeeded.connect(self._succeeded)
        self.controller.failed.connect(lambda message, details: self._error(message))
        self.controller.cancelled.connect(lambda: self.status.setText('Cancelled. Saved runs are unchanged.'))
        self.controller.finished.connect(self._finished)

        central = QWidget()
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)
        heading = QHBoxLayout()
        title = QLabel('Experiment workspace')
        title.setObjectName('app_title')
        heading.addWidget(title)
        heading.addStretch()
        self.setup_button = _button('Setup…', self._setup, heading)
        self.settings_button = _button('Numerical settings…', self._settings, heading)
        self.resources_button = _button('Resources…', self._resources, heading)
        layout.addLayout(heading)
        self.summary = QLabel()
        self.summary.setProperty('muted', True)
        self.summary.setWordWrap(True)
        layout.addWidget(self.summary)

        bar = QHBoxLayout()
        self.run_button = _button('Run experiment', self._run, bar)
        self.run_button.setObjectName('run_button')
        self.run_button.setShortcut('Ctrl+Return')
        self.cancel_button = _button('Cancel', self.controller.cancel, bar)
        self.reuse = QCheckBox('Reuse unchanged stages')
        self.reuse.setChecked(True)
        bar.addWidget(self.reuse)
        bar.addStretch()
        self.open_button = _button('Open run…', self._open, bar)
        self.save_button = _button('Save run…', self._save, bar)
        layout.addLayout(bar)
        selection = QHBoxLayout()
        selection.addWidget(QLabel('Inspect run'))
        self.run_box = QComboBox()
        self.run_box.setMinimumWidth(210)
        self.run_box.currentIndexChanged.connect(self._run_selected)
        selection.addWidget(self.run_box, 1)
        self.duplicate_button = _button('Use as new draft', self._duplicate_run, selection)
        self.pin_button = _button('Pin reference', self._pin, selection)
        selection.addWidget(QLabel('Step'))
        self.step_box = QComboBox()
        self.step_box.currentTextChanged.connect(lambda identity: self._select(identity, None))
        selection.addWidget(self.step_box, 1)
        layout.addLayout(selection)
        self.run_notice = QLabel()
        self.run_notice.setWordWrap(True)
        layout.addWidget(self.run_notice)

        self.tabs = QTabWidget()
        layout.addWidget(self.tabs, 1)
        self._experiment_page()
        self._results_page()
        self._focus_page()
        self._compare_page()
        self.tabs.currentChanged.connect(self._view_changed)
        self.progress = QProgressBar()
        self.progress.setRange(0, 1000)
        layout.addWidget(self.progress)
        self.status = QLabel('Ready. Define the sequence, then run and inspect it.')
        self.status.setWordWrap(True)
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(self.status)
        self._refresh()

    def _page(self, name):
        page = QWidget()
        layout = QVBoxLayout(page)
        self.tabs.addTab(page, name)
        return layout

    def _experiment_page(self):
        layout = self._page('Experiment')
        self.timeline = ScientificPlot(compact=True)
        self.timeline.selected.connect(self._select)
        layout.addWidget(self.timeline)
        row = QHBoxLayout()
        self.template = QComboBox()
        self.template.addItems(['Drive', 'Wait', 'Matrix Hamiltonian', 'Laser-driven atom'])
        row.addWidget(self.template)
        self.add_button = _button('Add step', self._add, row)
        self.replace_button = _button('Replace with template', lambda: self._add(replace=True), row)
        self.copy_button = _button('Duplicate', self._duplicate_step, row)
        self.remove_button = _button('Remove', self._remove, row)
        self.up_button = _button('Move earlier', lambda: self._move(-1), row)
        self.down_button = _button('Move later', lambda: self._move(1), row)
        row.addStretch()
        self.overview_mode = QComboBox()
        self.overview_mode.addItems(['Controls', 'Results'])
        self.overview_mode.currentIndexChanged.connect(self._draw_overview)
        row.addWidget(self.overview_mode)
        layout.addLayout(row)
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(['Stage', 'Physical model', 'Duration (s)', 'Result status'])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.itemSelectionChanged.connect(self._table_selected)
        self.table.itemDoubleClicked.connect(lambda item: self.tabs.setCurrentIndex(2))
        layout.addWidget(self.table)
        self.overview = ScientificPlot()
        self.overview.selected.connect(self._select)
        layout.addWidget(self.overview, 1)

    def _results_page(self):
        layout = self._page('Results')
        self.result_timeline = ScientificPlot(compact=True)
        self.result_timeline.selected.connect(self._select)
        layout.addWidget(self.result_timeline)
        self.results_plot = ScientificPlot()
        self.results_plot.selected.connect(self._select)
        layout.addWidget(self.results_plot, 1)
        row = QHBoxLayout()
        self.time_label = QLabel('Inspection time')
        row.addWidget(self.time_label)
        self.time_slider = QSlider(Qt.Orientation.Horizontal)
        self.time_slider.setRange(0, 1000)
        self.time_slider.valueChanged.connect(self._time_changed)
        row.addWidget(self.time_slider, 1)
        _button('Inspect selected step', lambda: self.tabs.setCurrentIndex(2), row)
        _button('Run evidence…', self._details, row)
        layout.addLayout(row)

    def _focus_page(self):
        layout = self._page('Step focus')
        self.focus_title = QLabel()
        self.focus_title.setObjectName('module_title')
        layout.addWidget(self.focus_title)
        splitter = QSplitter()
        self.input_view = _readonly()
        self.output_view = _readonly()
        middle = QWidget()
        controls = QVBoxLayout(middle)
        self.model_label = QLabel()
        self.model_label.setWordWrap(True)
        controls.addWidget(self.model_label)
        self.controls_scroll = QScrollArea()
        self.controls_scroll.setWidgetResizable(True)
        controls.addWidget(self.controls_scroll, 1)
        self.apply_button = _button('Apply physical controls', self._apply_controls, controls)
        self.model_button = _button('Model, resources and observables…', self._model, controls)
        self.states_button = _button('Full boundary states…', self._states, controls)
        splitter.addWidget(self.input_view)
        splitter.addWidget(middle)
        splitter.addWidget(self.output_view)
        splitter.setSizes([280, 400, 280])
        layout.addWidget(splitter, 1)
        self.focus_plot = ScientificPlot()
        self.focus_plot.selected.connect(self._select)
        layout.addWidget(self.focus_plot, 1)

    def _compare_page(self):
        layout = self._page('Compare')
        row = QHBoxLayout()
        self.reference_box, self.candidate_box = QComboBox(), QComboBox()
        for title, box in [('Reference', self.reference_box), ('Candidate', self.candidate_box)]:
            row.addWidget(QLabel(title))
            row.addWidget(box, 1)
            box.currentIndexChanged.connect(self._clear_comparison)
        self.compare_button = _button('Compare selected step', self._compare, row)
        layout.addLayout(row)
        self.allow_inputs = QCheckBox('Allow different initial or step-input states')
        self.allow_inputs.toggled.connect(self._clear_comparison)
        layout.addWidget(self.allow_inputs)
        self.mapping_button = _button('Declare equivalent observables…', self._mapping, layout)
        self.observable_mapping = None
        self.compare_plot = ScientificPlot()
        layout.addWidget(self.compare_plot, 1)
        self.compare_details = _readonly()
        self.compare_details.setMaximumHeight(180)
        layout.addWidget(self.compare_details)
        self._clear_comparison()

    @property
    def current_run(self):
        return self.runs.get(self.run_box.currentData())

    def _stage(self):
        return next((x for x in self.definition.stages if x.step_id == self.selected_step), None)

    def _stale(self):
        run = self.current_run
        if not run:
            return tuple(x.step_id for x in self.definition.stages)
        if not _same_initial(self.initial, run['initial']):
            return tuple(x.step_id for x in self.definition.stages)
        return ExperimentDefinition.from_dict(run['definition']).affected_stages(self.definition)

    def _intervals(self, *, draft=False):
        if draft or not self.current_run:
            t = self.initial['time_s']
            intervals = []
            for stage in self.definition.stages:
                end = t + stage.to_dict()['duration_s']
                intervals.append((stage.step_id, t, end))
                t = end
            return intervals
        return [(x['step_id'], float(x['time'][0]), float(x['time'][-1])) for x in self.current_run['stages']]

    def _refresh(self):
        self._refreshing = True
        ids = [x.step_id for x in self.definition.stages]
        if self.current_run:
            ids += [x['step_id'] for x in self.current_run['stages'] if x['step_id'] not in ids]
        if self.selected_step not in ids:
            self.selected_step = ids[0]
        self.step_box.clear()
        self.step_box.addItems(ids)
        self.step_box.setCurrentText(self.selected_step)
        stale = self._stale()
        self.summary.setText(f'{len(self.definition.stages)} stages · {len(self.definition.setup)} shared resources · '
                             f'Draft revision {self.definition.revision[:8]} · sequential quantum evolution')
        self.table.setRowCount(len(self.definition.stages))
        for row, stage in enumerate(self.definition.stages):
            d = stage.to_dict()
            state = 'Needs run' if not self.current_run else ('Stale — rerun' if stage.step_id in stale else 'Matches draft')
            for col, value in enumerate((stage.step_id, d['model'], f"{d['duration_s']:.6g}", state)):
                self.table.setItem(row, col, QTableWidgetItem(value))
            if stage.step_id == self.selected_step:
                self.table.selectRow(row)
        self.run_notice.setText('No saved run selected.' if not self.current_run else
            f"Showing saved run {self.current_run['run_id'][:8]}. " +
            ('Draft has changed; affected plots are retained as reference results.' if stale else 'Its inputs match this draft.'))
        self.timeline.timeline(self._intervals(draft=True), self.selected_step, stale, self.selected_time)
        self.result_timeline.timeline(self._intervals(), self.selected_step, time=self.selected_time)
        self._draw_overview()
        self._draw_results()
        self._draw_focus()
        self._refreshing = False
        self._sync()

    def _draw_overview(self):
        if self.overview_mode.currentText() == 'Results':
            self._plot_run(self.overview)
            return
        self.overview.begin(self._intervals(draft=True))
        for stage, (_, start, end) in zip(self.definition.stages, self._intervals(draft=True)):
            data = stage.to_dict()
            inputs = {**self.definition.resolved_resources(stage).get('model', {}), **data['inputs']}
            drive = inputs.get('rabi_rad_s')
            if isinstance(drive, (int, float, complex)):
                self.overview.axes.plot([start, end], [abs(drive)]*2, lw=2, label=stage.step_id)
            elif isinstance(drive, dict) and 'pulses' in drive:
                for pulse in drive['pulses']:
                    pstart = start + pulse['start_s']
                    self.overview.axes.plot([pstart, pstart+pulse['duration_s']],
                                           [pulse['amplitude_rad_s']]*2, lw=2)
        self.overview.finish('Declared Rabi controls · derived fields appear after execution', '|Ω| (rad/s)', self.selected_time)

    def _plot_run(self, plot, step_id=None):
        plot.begin(self._intervals())
        if self.current_run:
            for stage in self.current_run['stages']:
                if step_id is not None and stage['step_id'] != step_id:
                    continue
                for name, values in stage['series'].items():
                    if values.ndim == 1:
                        plot.axes.plot(stage['time'], np.real(values), label=f"{stage['step_id']} · {name}")
                        if np.iscomplexobj(values) and np.any(values.imag):
                            plot.axes.plot(stage['time'], values.imag, '--', label=f'{name} (imaginary)')
        plot.finish('Saved run observations' if self.current_run else 'Run the experiment to see observations',
                    'Expectation value', self.selected_time)

    def _draw_results(self):
        self._plot_run(self.results_plot)
        intervals = self._intervals()
        start, end = intervals[0][1], intervals[-1][2]
        self.time_slider.blockSignals(True)
        self.time_slider.setValue(round(1000 * min(1, max(0, (self.selected_time-start)/(end-start)))))
        self.time_slider.blockSignals(False)
        self.time_label.setText(f'Inspection time: {self.selected_time:.6g} s')

    def _draw_focus(self):
        stage = self._stage()
        self.focus_title.setText(self.selected_step)
        observed = next((x for x in self.current_run['stages'] if x['step_id'] == self.selected_step), None) if self.current_run else None
        self.input_view.setPlainText('INPUT\nRun this stage to inspect its incoming physical state.')
        self.output_view.setPlainText('OUTPUT\nRun this stage to inspect its outgoing physical state.')
        if observed:
            for widget, title, state, time in (
                (self.input_view, 'INPUT', observed['input'], observed['time'][0]),
                (self.output_view, 'OUTPUT', observed['output'], observed['time'][-1]),
            ):
                widget.setPlainText(f"{title} · run {self.current_run['run_id'][:8]}\n" +
                    ('STALE FOR DRAFT\n' if self.selected_step in self._stale() else '') +
                    state_summary(state, observed['representation'], time))
        old = self.controls_scroll.takeWidget()
        if old is not None:
            old.deleteLater()
        self._focus_form, self._focus_original, self._focus_id = None, None, None
        if stage:
            data = stage.to_dict()
            resolved = self.definition.resolved_resources(stage)
            effective = {**resolved.get('model', {}), **data['inputs']}
            if data['model'] == 'two_level':
                effective = {'rabi_rad_s': 0.0, 'detuning_rad_s': 0.0,
                             'decay_rate_s': 0.0, 'dephasing_rate_s': 0.0, **effective}
            if data['model'] in ('two_level', 'laser_driven_atom') and isinstance(effective.get('rabi_rad_s'), (int, float, complex)):
                drive = effective.pop('rabi_rad_s')
                effective = {'rabi_amplitude_rad_s': float(abs(drive)),
                             'rabi_phase_rad': float(np.angle(drive)), **effective}
            values = {'duration_s': data['duration_s'], 'physical_controls': effective}
            self._focus_original = deepcopy(values)
            self._focus_id = stage.step_id
            self._focus_form = ValueForm(values)
            self.controls_scroll.setWidget(self._focus_form)
            self.model_label.setText(f"Model: {data['model']}\nResources: " +
                                     (', '.join(f'{a} → {b}' for a, b in data['resources'].items()) or 'local inputs') +
                                     '\nEdits create local inputs; shared resources are preserved.')
            assumptions = {
                'two_level': 'Rotating-frame two-level approximation; motion omitted.',
                'laser_driven_atom': 'Selected atomic transition; other levels and motion omitted.',
                'matrix': 'Time-independent Hamiltonian in the declared finite tensor basis.',
            }
            self.model_label.setText(self.model_label.text() + '\n' + assumptions[data['model']])
        else:
            self.model_label.setText('This saved stage is absent from the draft. Use the run as a new draft to edit it.')
        self._plot_run(self.focus_plot, self.selected_step)

    def _apply_controls(self, checked=False, *, refresh=True):
        if self._focus_form is None or self.controller.busy:
            return True
        try:
            values = self._focus_form.values()
            if _pack(values) == _pack(self._focus_original):
                return True
            stage = next(x for x in self.definition.stages if x.step_id == self._focus_id)
            data = stage.to_dict()
            data['duration_s'] = values['duration_s']
            controls = values['physical_controls']
            original_controls = self._focus_original['physical_controls']
            if 'rabi_amplitude_rad_s' in controls:
                amplitude = float(controls['rabi_amplitude_rad_s'])
                phase = float(controls['rabi_phase_rad'])
                if not np.isfinite(amplitude) or amplitude < 0 or not np.isfinite(phase):
                    raise ValueError('Rabi amplitude must be finite and nonnegative; phase must be finite')
                if any(controls[k] != original_controls[k] for k in ('rabi_amplitude_rad_s', 'rabi_phase_rad')):
                    data['inputs']['rabi_rad_s'] = complex(amplitude * np.exp(1j*phase))
            for name, value in controls.items():
                if name in ('rabi_amplitude_rad_s', 'rabi_phase_rad'):
                    continue
                if _pack(value) != _pack(self._focus_original['physical_controls'].get(name)):
                    data['inputs'][name] = value
            updated = ExperimentStage.from_dict(data)
            self.definition = self.definition.revise(stages=[updated if x.step_id == stage.step_id else x for x in self.definition.stages])
            self._focus_original = deepcopy(values)
            self._clear_comparison()
            if refresh:
                self._refresh()
            return True
        except Exception as error:
            self._error(str(error))
            return False

    def _select(self, identity, time):
        if self._refreshing or not identity or not self._apply_controls(refresh=False):
            return
        changed = identity != self.selected_step
        self.selected_step = identity
        if time is not None:
            self.selected_time = float(time)
        elif changed:
            match = next((x for x in self._intervals(draft=True) if x[0] == identity), None)
            if match:
                self.selected_time = match[1]
        if changed:
            self._clear_comparison()
        self._refresh()

    def _table_selected(self):
        if not self._refreshing and self.table.currentRow() >= 0:
            self._select(self.table.item(self.table.currentRow(), 0).text(), None)

    def _time_changed(self, value):
        intervals = self._intervals()
        time = intervals[0][1] + value / 1000 * (intervals[-1][2]-intervals[0][1])
        identity = next((name for name, start, end in intervals if start <= time < end), intervals[-1][0])
        self._select(identity, time)

    def _view_changed(self):
        if not self._refreshing and self._apply_controls(refresh=False):
            self._refresh()

    def _replace_stage(self, data):
        updated = ExperimentStage.from_dict(data)
        self.definition = self.definition.revise(stages=[updated if x.step_id == self.selected_step else x for x in self.definition.stages])
        self.selected_step = updated.step_id
        self._clear_comparison()
        self._refresh()

    @_guard_action
    def _model(self):
        if not self._apply_controls() or not self._stage():
            return
        original = self._stage().to_dict()
        values = {key: original[key] for key in ('model', 'inputs', 'resources', 'overrides', 'record', 'representation', 'conversion')}
        def validate(values):
            stage = ExperimentStage.from_dict({**original, **values})
            self.definition.revise(stages=[stage if x.step_id == self.selected_step else x for x in self.definition.stages])
        dialog = EditDialog('Physical model and connections', values, self, validate=validate,
            structured=('inputs', 'resources', 'overrides', 'representation', 'conversion'),
            description='Models: two_level, laser_driven_atom, matrix. Bind resources by setup identity. '
                        'Representation changes require an explicit conversion. Entries are literal parameter data.')
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self._replace_stage({**original, **dialog.result_values})

    @_guard_action
    def _setup(self):
        if not self._apply_controls():
            return
        values = {'apparatus': self.definition.setup, 'initial_state': deepcopy(self.initial)}
        def validate(values):
            self.definition.revise(setup=values['apparatus'])
            if not np.isfinite(np.asarray(values['initial_state']['state'], dtype=complex)).all():
                raise ValueError('Initial state must contain finite amplitudes')
            from xscript.runtime.backends.qutip import QuantumRepresentation
            QuantumRepresentation(**values['initial_state']['representation'])
            if not np.isfinite(values['initial_state']['time_s']):
                raise ValueError('Initial time must be finite')
        dialog = EditDialog('Experiment setup', values, self, validate=validate,
            description='Shared apparatus and initial physical state. Step overrides remain local. '
                        'Changing an initial frame does not transform stage Hamiltonians.')
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.definition = self.definition.revise(setup=dialog.result_values['apparatus'])
            self.initial = dialog.result_values['initial_state']
            self._clear_comparison()
            self._refresh()

    @_guard_action
    def _resources(self):
        if not self._apply_controls():
            return
        dialog = EditDialog('Add, rename or remove shared resources',
            {'apparatus': self.definition.setup}, self, structured=('apparatus',),
            description='Resource names are stable identities referenced by steps. '
                        'Enter parameter dictionaries. Removing a resource still used by a step is rejected.',
            validate=lambda values: self.definition.revise(setup=values['apparatus']))
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.definition = self.definition.revise(setup=dialog.result_values['apparatus'])
            self._refresh()

    @_guard_action
    def _settings(self):
        if not self._apply_controls() or not self._stage():
            return
        original = self._stage().to_dict()
        values = {'apply_to_all_stages': False, 'num_steps': original['num_steps'],
                  'solver': original['solver'], 'solver_options': original['solver_options']}
        def updated(values):
            settings = {key: values[key] for key in ('num_steps', 'solver', 'solver_options')}
            return [ExperimentStage.from_dict({**x.to_dict(), **settings})
                    if values['apply_to_all_stages'] or x.step_id == self.selected_step else x
                    for x in self.definition.stages]
        dialog = EditDialog('Numerical settings', values, self,
            structured=('solver_options',), validate=lambda values: updated(values),
            description='Numerical settings for the selected step, or explicitly all steps. '
                        'Physical durations remain in step controls. Solvers: auto, sesolve, mesolve.')
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.definition = self.definition.revise(stages=updated(dialog.result_values))
            self._refresh()

    @_guard_action
    def _add(self, checked=False, *, replace=False):
        if not self._apply_controls():
            return
        previous = self._stage() if replace else None
        if replace and previous is None:
            return
        template = self.template.currentText()
        rep = previous.representation if previous else self.definition.stages[0].representation
        name = previous.step_id if previous else f'{template} {len(self.definition.stages)+1}'
        while not replace and any(x.step_id == name for x in self.definition.stages):
            name += ' copy'
        setup = self.definition.setup
        if template == 'Matrix Hamiltonian':
            n = int(np.prod(rep.dimensions))
            inputs = {'hamiltonian_rad_s': np.zeros((n, n)).tolist(),
                      'observables': {'population_0': np.diag([1]+[0]*(n-1)).tolist()}}
            stage = ExperimentStage(name, 'matrix', 1e-6, rep, inputs=inputs, record=('population_0',))
        elif template == 'Laser-driven atom':
            from xscript.physics.experiments import default_laser_experiment
            sample = default_laser_experiment()
            resources = {'atom': {'species': 'Rb85'},
                'transition': {'initial': {'n': 5, 'l': 0, 'j': .5, 'f': 3, 'mf': 3},
                               'final': {'n': 5, 'l': 1, 'j': 1.5, 'f': 4, 'mf': 4}, 'q': 1},
                'laser': {'name': 'Drive', 'wavelength_nm': sample.laser.wavelength_nm,
                          'power_mw': .01, 'waist_um': 30.0, 'polarization': 1},
                'attenuation': {'power_transmission': .5}}
            bindings = {}
            for alias, params in resources.items():
                identity = f'{name} / {alias}'
                while identity in setup:
                    identity += ' copy'
                setup[identity] = params
                bindings[alias] = identity
            stage = ExperimentStage(name, 'laser_driven_atom', 1e-6, rep, resources=bindings)
        else:
            stage = ExperimentStage(name, 'two_level', 1e-6, rep,
                                    inputs={'rabi_rad_s': 0.0 if template == 'Wait' else 6.283185307e6})
        if previous:
            data = stage.to_dict()
            data.update({key: previous.to_dict()[key] for key in ('duration_s', 'num_steps', 'solver', 'solver_options')})
            stage = ExperimentStage.from_dict(data)
            stages = [stage if x.step_id == previous.step_id else x for x in self.definition.stages]
        else:
            stages = (*self.definition.stages, stage)
        self.definition = self.definition.revise(setup=setup, stages=stages)
        self.selected_step = name
        self._refresh()

    @_guard_action
    def _duplicate_step(self):
        if not self._apply_controls() or not self._stage():
            return
        data = self._stage().to_dict()
        data['step_id'] += ' copy'
        while any(x.step_id == data['step_id'] for x in self.definition.stages):
            data['step_id'] += ' copy'
        self.definition = self.definition.revise(stages=(*self.definition.stages, ExperimentStage.from_dict(data)))
        self.selected_step = data['step_id']
        self._refresh()

    @_guard_action
    def _remove(self):
        if not self._apply_controls() or not self._stage() or len(self.definition.stages) == 1:
            return
        self.definition = self.definition.revise(stages=[x for x in self.definition.stages if x.step_id != self.selected_step])
        self._refresh()

    @_guard_action
    def _move(self, direction):
        if not self._apply_controls() or not self._stage():
            return
        stages = list(self.definition.stages)
        index = next(i for i, stage in enumerate(stages) if stage.step_id == self.selected_step)
        target = index + direction
        if 0 <= target < len(stages):
            stages[index], stages[target] = stages[target], stages[index]
            self.definition = self.definition.revise(stages=stages)
            self._refresh()

    def _start_job(self, request):
        if self.controller.busy:
            return
        try:
            self.controller.start(workspace_job, request)
        except Exception as error:
            self._error(str(error))
            self._sync()

    def _run(self):
        if not self._apply_controls():
            return
        self._start_job({'action': 'run', 'definition': self.definition.to_dict(),
                         'initial': deepcopy(self.initial), 'directory': str(self.cache / uuid4().hex),
                         'reference': self.current_run['directory'] if self.current_run else None,
                         'reuse': self.reuse.isChecked()})

    def _open(self):
        if not self._apply_controls():
            return
        directory = QFileDialog.getExistingDirectory(self, 'Open experiment run bundle')
        if directory:
            self._start_job({'action': 'open', 'directory': directory, 'cache': str(self.cache / uuid4().hex)})

    def _save(self):
        if not self.current_run:
            return
        parent = QFileDialog.getExistingDirectory(self, 'Choose a parent folder for a new saved run')
        if parent:
            name, ok = QInputDialog.getText(self, 'Save run', 'New folder name', text=f"run-{self.current_run['run_id'][:8]}")
            if ok and name and Path(name).name == name and name not in ('.', '..'):
                self._start_job({'action': 'save', 'source': self.current_run['directory'],
                                 'directory': str(Path(parent) / name)})

    def _run_selected(self):
        if self._refreshing:
            return
        if self._apply_controls(refresh=False):
            intervals = self._intervals()
            self.selected_time = min(intervals[-1][2], max(intervals[0][1], self.selected_time))
            self._refresh()

    def _duplicate_run(self):
        if self.current_run and self._apply_controls():
            self.definition = ExperimentDefinition.from_dict(self.current_run['definition']).revise()
            self.initial = deepcopy(self.current_run['initial'])
            self._refresh()

    def _pin(self):
        if self.current_run:
            self.reference_box.setCurrentIndex(self.reference_box.findData(self.current_run['run_id']))
            self.tabs.setCurrentIndex(3)

    def _mapping(self):
        dialog = EditDialog('Observable equivalence', {'mapping': self.observable_mapping or {}}, self,
            structured=('mapping',), description='Map reference observable names to candidate names. '
                'This declares their physical equivalence; names alone cannot establish it.',
            validate=lambda values: self._validate_mapping(values['mapping']))
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.observable_mapping = dialog.result_values['mapping'] or None
            self._clear_comparison()

    @staticmethod
    def _validate_mapping(value):
        if not isinstance(value, dict) or any(not isinstance(k, str) or not isinstance(v, str) for k, v in value.items()):
            raise ValueError('Use a dictionary of reference names to candidate names')

    def _compare(self):
        left = self.runs.get(self.reference_box.currentData())
        right = self.runs.get(self.candidate_box.currentData())
        if left and right:
            if any(self.selected_step not in {x['step_id'] for x in run['stages']} for run in (left, right)):
                self._error('Select a step that exists in both the reference and candidate run.')
                return
            self._start_job({'action': 'compare', 'reference': left['directory'], 'candidate': right['directory'],
                'step_id': self.selected_step, 'observables': self.observable_mapping,
                'allow_different_inputs': self.allow_inputs.isChecked()})

    def _clear_comparison(self, *args):
        self._comparison = None
        if not hasattr(self, 'compare_plot'):
            return
        self.compare_plot.begin()
        self.compare_plot.finish('Choose two runs and compare the selected step')
        self.compare_details.setPlainText('Comparisons use saved runs on a common time grid. '
                                         'Select a reference and candidate; stage inputs are checked.')

    def _details(self):
        if not self.current_run:
            return
        dialog = QDialog(self)
        dialog.setWindowTitle('Saved run evidence')
        dialog.resize(850, 600)
        layout = QVBoxLayout(dialog)
        view = _readonly()
        # Avoid dumping large state/operator arrays into a text widget.
        def summarize(value):
            if isinstance(value, np.ndarray):
                return {'array_shape': value.shape, 'dtype': str(value.dtype)}
            if isinstance(value, dict):
                return {k: summarize(v) for k, v in value.items()}
            if isinstance(value, (tuple, list)):
                return [summarize(v) for v in value]
            return value
        view.setPlainText(pprint.pformat(summarize({s['step_id']: s['metadata'] for s in self.current_run['stages']}), width=100))
        layout.addWidget(view)
        dialog.exec()

    def _states(self):
        if not self.current_run:
            return
        stage = next((x for x in self.current_run['stages'] if x['step_id'] == self.selected_step), None)
        if stage is None:
            return
        dialog = QDialog(self)
        dialog.setWindowTitle(f"Boundary states · {stage['step_id']} · run {self.current_run['run_id'][:8]}")
        dialog.resize(850, 600)
        layout = QVBoxLayout(dialog)
        view = _readonly()
        view.setPlainText(pprint.pformat({'representation': stage['representation'],
            'input_time_s': float(stage['time'][0]), 'output_time_s': float(stage['time'][-1]),
            'input_state': stage['input'].tolist(), 'output_state': stage['output'].tolist()}, width=100))
        layout.addWidget(view)
        dialog.exec()

    def _started(self):
        self.status.setText('Working…')
        self.progress.setRange(0, 0)
        self._sync()

    def _progress(self, progress):
        self.progress.setRange(0, 1000)
        self.progress.setValue(round(progress.fraction*1000))
        self.status.setText(f'Running · {progress.steps_completed:,} / {progress.total_steps:,} intervals')

    def _succeeded(self, result):
        action = result['action']
        if action in ('run', 'open'):
            view = result['view']
            self.runs[view['run_id']] = view
            self._refreshing = True
            for box in (self.run_box, self.reference_box, self.candidate_box):
                if box.findData(view['run_id']) < 0:
                    box.addItem(f"Run {view['run_id'][:8]} · revision {view['definition']['revision'][:8]}", view['run_id'])
            self.run_box.setCurrentIndex(self.run_box.findData(view['run_id']))
            self.candidate_box.setCurrentIndex(self.candidate_box.findData(view['run_id']))
            self._refreshing = False
            self._refresh()
            self.status.setText(f"Run available · {view['reused_stages']} unchanged stages reused. Save run to keep a permanent copy.")
            self.tabs.setCurrentIndex(1)
        elif action == 'save':
            self.status.setText(f"Saved to {result['directory']}")
        elif action == 'compare':
            data = result['comparison']
            self._comparison = data
            self.compare_plot.begin()
            for name, values in data['observables'].items():
                self.compare_plot.axes.plot(data['time_s'], np.real(values['reference']), label=f'{name} · reference')
                self.compare_plot.axes.plot(data['time_s'], np.real(values['candidate']), '--', label=f'{name} · candidate')
            self.compare_plot.finish(f"{data['step_id']} · {data['reference_run_id'][:8]} vs {data['candidate_run_id'][:8]}", 'Expectation value')
            lines = [f"Same experiment input: {data['initial_state_equal']} · Same step input: {data['stage_input_equal']}"]
            lines += [f"{name}: maximum absolute difference {values['max_abs_difference']:.6g}" for name, values in data['observables'].items()]
            lines += ['Changes:', pprint.pformat(data['changes'], width=100)]
            self.compare_details.setPlainText('\n'.join(lines))
            self.status.setText('Comparison complete. Differences describe the selected saved runs.')
        self.progress.setRange(0, 1000)
        self.progress.setValue(1000)

    def _finished(self):
        self.progress.setRange(0, 1000)
        self._sync()
        if self._closing:
            self.close()

    def _sync(self):
        idle = not self.controller.busy and not self._closing
        for widget in (self.setup_button, self.resources_button, self.settings_button, self.run_button, self.open_button,
                       self.template, self.add_button, self.replace_button, self.copy_button, self.remove_button,
                       self.up_button, self.down_button, self.duplicate_button, self.apply_button,
                       self.model_button, self.reuse, self.controls_scroll):
            widget.setEnabled(idle)
        self.settings_button.setEnabled(idle and self._stage() is not None)
        self.apply_button.setEnabled(idle and self._stage() is not None)
        self.model_button.setEnabled(idle and self._stage() is not None)
        self.replace_button.setEnabled(idle and self._stage() is not None)
        self.save_button.setEnabled(idle and self.current_run is not None)
        self.duplicate_button.setEnabled(idle and self.current_run is not None)
        self.pin_button.setEnabled(idle and self.current_run is not None)
        self.states_button.setEnabled(self.current_run is not None)
        self.cancel_button.setEnabled(self.controller.busy and not self._closing)
        for widget in (self.reference_box, self.candidate_box, self.allow_inputs, self.mapping_button):
            widget.setEnabled(idle)
        self.compare_button.setEnabled(idle and bool(self.runs))

    def _error(self, message):
        self.status.setText(f'Could not complete the action: {message}')
        self.progress.setRange(0, 1000)

    def closeEvent(self, event):
        if self.controller.busy:
            self._closing = True
            self.controller.cancel()
            self.status.setText('Cancelling before closing…')
            self._sync()
            event.ignore()
        else:
            # Cached runs are deliberately retained; Save run creates permanent user-owned copies.
            event.accept()
