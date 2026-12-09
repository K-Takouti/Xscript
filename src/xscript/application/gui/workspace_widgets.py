"""Small scientific editors and embedded plots for the experiment workspace."""
import ast
from copy import deepcopy
from itertools import product
import pprint

import numpy as np
from PyQt6.QtCore import pyqtSignal
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QFormLayout, QLineEdit, QCheckBox, QGroupBox,
    QPlainTextEdit, QDialog, QDialogButtonBox, QLabel, QScrollArea, QComboBox,
)
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from matplotlib.figure import Figure


def label(name):
    if name in ('decay_rate_s', 'dephasing_rate_s'):
        return name[:-2].replace('_', ' ').capitalize() + ' (1/s)'
    for suffix, unit in (('_rad_s', 'rad/s'), ('_rad', 'rad'), ('_hz', 'Hz'),
                         ('_nm', 'nm'), ('_um', 'µm'), ('_mw', 'mW'), ('_s', 's')):
        if name.endswith(suffix):
            return name[:-len(suffix)].replace('_', ' ').capitalize() + f' ({unit})'
    return name.replace('_', ' ').capitalize()


class ValueForm(QWidget):
    """Typed scalar fields and nested groups; structured arrays use literal data only."""
    def __init__(self, values, parent=None, *, structured=()):
        super().__init__(parent)
        self.fields = {}
        layout = QFormLayout(self)
        for name, value in values.items():
            choices = {
                'model': ('two_level', 'laser_driven_atom', 'matrix'),
                'solver': ('auto', 'sesolve', 'mesolve'),
                'kind': ('ket', 'density_matrix'), 'species': ('Rb85', 'Rb87'),
            }
            if name in choices and isinstance(value, str):
                field = QComboBox()
                field.addItems(choices[name])
                if value not in choices[name]:
                    field.addItem(value)
                field.setCurrentText(value)
                layout.addRow(label(name), field)
            elif name in structured:
                field = QPlainTextEdit(pprint.pformat(value, width=65))
                field.setMinimumHeight(100)
                layout.addRow(label(name), field)
            elif isinstance(value, dict):
                field = ValueForm(value)
                group = QGroupBox(label(name))
                inner = QVBoxLayout(group)
                inner.addWidget(field)
                layout.addRow(group)
            elif isinstance(value, bool):
                field = QCheckBox()
                field.setChecked(value)
                layout.addRow(label(name), field)
            elif isinstance(value, (list, tuple)) or value is None:
                field = QPlainTextEdit(pprint.pformat(value, width=65))
                field.setMaximumHeight(110)
                field.setToolTip('Literal data: numbers, lists, dictionaries and complex values such as 1+2j.')
                layout.addRow(label(name), field)
            else:
                field = QLineEdit(str(value))
                layout.addRow(label(name), field)
            self.fields[name] = (deepcopy(value), field)

    def values(self):
        result = {}
        for name, (original, field) in self.fields.items():
            try:
                if isinstance(field, ValueForm):
                    value = field.values()
                elif isinstance(field, QComboBox):
                    value = field.currentText()
                elif isinstance(field, QCheckBox):
                    value = field.isChecked()
                elif isinstance(field, QPlainTextEdit):
                    value = ast.literal_eval(field.toPlainText())
                elif isinstance(original, str):
                    value = field.text()
                else:
                    value = ast.literal_eval(field.text())
                    if not isinstance(value, (int, float, complex)) or isinstance(value, bool):
                        raise ValueError('Enter a number')
                result[name] = value
            except (ValueError, SyntaxError) as error:
                raise ValueError(f'{label(name)}: {error}') from error
        return result


class EditDialog(QDialog):
    def __init__(self, title, values, parent=None, *, description='', validate=None, structured=()):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.resize(650, 650)
        self.validate = validate
        self.result_values = None
        layout = QVBoxLayout(self)
        if description:
            note = QLabel(description)
            note.setWordWrap(True)
            layout.addWidget(note)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        self.form = ValueForm(values, structured=structured)
        scroll.setWidget(self.form)
        layout.addWidget(scroll)
        self.error = QLabel()
        self.error.setObjectName('error')
        self.error.setWordWrap(True)
        self.error.hide()
        layout.addWidget(self.error)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self._accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _accept(self):
        try:
            values = self.form.values()
            if self.validate:
                self.validate(values)
            self.result_values = values
            self.accept()
        except Exception as error:
            self.error.setText(str(error))
            self.error.show()


class ScientificPlot(FigureCanvasQTAgg):
    selected = pyqtSignal(str, float)

    def __init__(self, *, compact=False):
        self.figure = Figure(figsize=(7, 1.4 if compact else 3.5), tight_layout=True)
        super().__init__(self.figure)
        self.axes = self.figure.add_subplot(111)
        self.intervals = []
        self.cursor = None
        self.setMinimumHeight(110 if compact else 220)
        self.mpl_connect('button_press_event', self._click)

    def _click(self, event):
        if event.inaxes != self.axes or event.xdata is None:
            return
        time = event.xdata
        for index, (identity, start, end) in enumerate(self.intervals):
            if start <= time < end or (index == len(self.intervals)-1 and time == end):
                self.selected.emit(identity, time)
                break

    def begin(self, intervals=()):
        self.axes.clear()
        self.intervals = list(intervals)
        self.cursor = None
        self.axes.spines[['top', 'right']].set_visible(False)
        self.axes.grid(alpha=.15)

    def finish(self, title='', y_label='', time=None):
        self.axes.set_title(title, loc='left', fontsize=11)
        self.axes.set_xlabel('Time (s)')
        self.axes.set_ylabel(y_label)
        if time is not None:
            self.cursor = self.axes.axvline(time, color='#8c427b', lw=1, alpha=.7)
        handles, labels = self.axes.get_legend_handles_labels()
        if labels:
            self.axes.legend(fontsize=8, loc='best')
        self.draw_idle()

    def timeline(self, intervals, selected, stale=(), time=None):
        self.begin(intervals)
        for identity, start, end in intervals:
            color = '#b77b35' if identity in stale else '#176f68'
            self.axes.barh(0, end-start, left=start, height=.5, color=color,
                           alpha=1 if identity == selected else .45,
                           edgecolor='white', linewidth=2)
            self.axes.text((start+end)/2, 0, identity, ha='center', va='center', fontsize=9)
        self.axes.set_yticks([])
        self.finish('Sequence · select a stage or time', time=time)


def state_summary(array, representation, time):
    array = np.asarray(array)
    density = array @ array.conj().T if array.shape[1] == 1 else array
    names = [' · '.join(x) for x in product(*representation['basis'])]
    lines = [f'Time: {time:.6g} s', f"Frame: {representation['frame']}", '', 'Populations']
    lines.extend(f'{name}: {density[i, i].real:.6g}' for i, name in enumerate(names[:24]))
    if len(names) > 24:
        lines.append('Additional levels omitted from this summary.')
    if len(names) > 1:
        lines += ['', f'Coherence ρ₀₁: {density[0, 1]:.6g}',
                  f'Phase of ρ₀₁: {np.angle(density[0, 1]):.6g} rad']
    lines += ['', 'Simulated boundary state; inspection does not measure the system.']
    return '\n'.join(lines)
