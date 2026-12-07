"""Generic PyQt6 rendering of the toolkit-independent parameter descriptions."""

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QCheckBox, QComboBox, QHBoxLayout, QLabel, QLineEdit,
    QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget,
)

from .binding import ModelBinding, display_value


class ParameterForm(QWidget):
    """Create editors, nested groups and change connections from one binding."""

    changed = pyqtSignal(str)

    def __init__(self, binding: ModelBinding, parent=None):
        super().__init__(parent)
        self.binding = binding
        self.editors = {}
        self._readers = {}
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Parameter", "Value (model units)"])
        self.tree.setColumnWidth(0, 265)
        self.tree.setAlternatingRowColors(True)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.tree)
        for child in binding.root.children:
            self._add(child, self.tree, depth=0)

    def _add(self, node, parent, depth):
        item = QTreeWidgetItem(parent, [node.label])
        item.setToolTip(0, node.description)
        if node.kind in ("group", "sequence"):
            for child in node.children:
                self._add(child, item, depth + 1)
            item.setExpanded(node.editable and depth < 2)
            return
        if not node.editable:
            label = QLabel(display_value(node) or "None")
            label.setTextFormat(Qt.TextFormat.PlainText)
            label.setToolTip("Read-only: declared constant, derived field, or unsupported editor type")
            self.tree.setItemWidget(item, 1, label)
            return
        if node.kind == "bool":
            editor = QCheckBox()
            editor.setChecked(bool(node.value))
            read = editor.isChecked
            signal = editor.toggled
        elif node.kind == "choice":
            editor = QComboBox()
            for choice in node.choices:
                editor.addItem(str(getattr(choice, "value", choice)))
            if node.value is not None:
                editor.setCurrentIndex(node.choices.index(node.value))
            read = lambda: node.choices[editor.currentIndex()]
            signal = editor.currentIndexChanged
        else:
            editor = QLineEdit(display_value(node))
            editor.setPlaceholderText({
                "float": "Number, e.g. 1.5e-6", "complex": "Complex, e.g. 1e6+2e5j",
                "int": "Integer", "str": "Text",
            }[node.kind])
            read = editor.text
            signal = editor.textChanged
        editor.setObjectName(node.path)
        editor.setToolTip(node.description)
        signal.connect(lambda _value, path=node.path: self.changed.emit(path))
        self.editors[node.path] = editor
        if node.optional:
            container = QWidget()
            row = QHBoxLayout(container)
            row.setContentsMargins(0, 0, 0, 0)
            enabled = QCheckBox("Set")
            enabled.setObjectName(f"{node.path}.enabled")
            enabled.setChecked(node.value is not None)
            editor.setEnabled(enabled.isChecked())
            enabled.toggled.connect(editor.setEnabled)
            enabled.toggled.connect(lambda _value, path=node.path: self.changed.emit(path))
            row.addWidget(enabled)
            row.addWidget(editor)
            self._readers[node.path] = lambda: read() if enabled.isChecked() else None
            self.tree.setItemWidget(item, 1, container)
        else:
            self._readers[node.path] = read
            self.tree.setItemWidget(item, 1, editor)

    def snapshot(self):
        return self.binding.snapshot({path: read() for path, read in self._readers.items()})
