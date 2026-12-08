"""Generated module navigation, cards and editors; no domain-class imports."""

from collections import Counter
from dataclasses import replace

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QColor, QIcon, QPixmap
from PyQt6.QtWidgets import (
    QCheckBox, QComboBox, QFormLayout, QFrame, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QScrollArea, QSplitter, QStackedWidget, QTreeWidget,
    QTreeWidgetItem, QVBoxLayout, QWidget,
)

from .binding import ModelBinding, display_value
from .presentation import PresentationCatalog, humanize
from .theme import ROLE_COLORS


def _label(text, *, name="", muted=False):
    label = QLabel(text)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setWordWrap(True)
    label.setObjectName(name)
    label.setProperty("muted", muted)
    return label


def _badge(presentation):
    badge = _label(presentation.role.value.upper(), name="role_badge")
    badge.setStyleSheet(f"color: {ROLE_COLORS[presentation.role]};")
    return badge


class ParameterForm(QWidget):
    """Browse actual object composition and edit one module at a time.

    All editors share one ModelBinding and snapshot, including modules outside
    the current view. The catalog only affects presentation, never calculations.
    """

    changed = pyqtSignal(str)

    def __init__(self, binding: ModelBinding, parent=None, *, presentation=None,
                 title="Parameters", description=""):
        super().__init__(parent)
        self.binding = binding
        self.presentation = presentation or PresentationCatalog()
        self.editors = {}
        self._readers = {}
        self.modules = {}
        self._parents = {}
        self._items = {}
        self._page_indices = {}

        def collect(node, parent_path=None):
            if node.kind not in ("group", "sequence"):
                return
            self.modules[node.path] = node
            self._parents[node.path] = parent_path
            for child in node.children:
                collect(child, node.path)

        collect(binding.root)
        self.presentation.validate(self.modules)
        self._presentations = {
            path: self.presentation.describe(node) for path, node in self.modules.items()
        }
        # Repeated types (e.g. initial/final levels) need their field names too.
        for node in self.modules.values():
            children = [child for child in node.children if child.path in self.modules]
            titles = Counter(self._presentations[child.path].title for child in children)
            for child in children:
                spec = self._presentations[child.path]
                if titles[spec.title] > 1:
                    self._presentations[child.path] = replace(
                        spec, title=f"{humanize(child.name)} · {spec.title}",
                    )
        self._title = title
        self._description = description

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        splitter = QSplitter(Qt.Orientation.Horizontal)
        layout.addWidget(splitter)
        sidebar = QWidget()
        sidebar_layout = QVBoxLayout(sidebar)
        sidebar_layout.setContentsMargins(12, 14, 8, 8)
        sidebar_layout.addWidget(_label("MODULES", name="section_title"))
        self.search = QLineEdit()
        self.search.setPlaceholderText("Find a module or parameter…")
        self.search.setClearButtonEnabled(True)
        self.search.setAccessibleName("Find a module or parameter")
        sidebar_layout.addWidget(self.search)
        self.tree = QTreeWidget()
        self.tree.setHeaderHidden(True)
        self.tree.setIndentation(16)
        self.tree.setMinimumWidth(210)
        sidebar_layout.addWidget(self.tree, 1)
        sidebar_layout.addWidget(_label(
            "Nested modules show which inputs belong together.", muted=True,
        ))
        splitter.addWidget(sidebar)
        self.stack = QStackedWidget()
        self.stack.setMinimumWidth(360)
        splitter.addWidget(self.stack)
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([280, 720])
        splitter.setChildrenCollapsible(False)
        for path, node in self.modules.items():
            spec = self._presentations[path]
            parent_path = self._parents[path]
            item = QTreeWidgetItem(
                self.tree if parent_path is None else self._items[parent_path],
                ["Overview" if path == "" else spec.title],
            )
            item.setData(0, Qt.ItemDataRole.UserRole, path)
            item.setToolTip(0, f"{spec.role.value}: {spec.description or spec.title}")
            swatch = QPixmap(8, 8)
            swatch.fill(QColor(ROLE_COLORS[spec.role]))
            item.setIcon(0, QIcon(swatch))
            item.setExpanded(path == "" or parent_path == "" or node.kind == "sequence")
            self._items[path] = item
            self._page_indices[path] = self.stack.addWidget(self._make_page(node))
        self.tree.currentItemChanged.connect(self._selection_changed)
        self.search.textChanged.connect(self._filter)
        self.select_module("")

    def _selection_changed(self, current, previous):
        if current is not None:
            path = current.data(0, Qt.ItemDataRole.UserRole)
            self.stack.setCurrentIndex(self._page_indices[path])

    def select_module(self, path):
        item = self._items[path]
        # Navigation links should work even if a previous search hid the target.
        if item.isHidden():
            self.search.clear()
        ancestor = item.parent()
        while ancestor is not None:
            if ancestor.isHidden():
                self.search.clear()
            ancestor.setExpanded(True)
            ancestor = ancestor.parent()
        self.tree.setCurrentItem(item)
        self.tree.scrollToItem(item)

    def _filter(self, text):
        query = text.casefold().strip()

        def visit(item):
            node = self.modules[item.data(0, Qt.ItemDataRole.UserRole)]
            spec = self._presentations[node.path]
            terms = [spec.title, spec.role.value, spec.description, node.path]
            terms.extend(child.label for child in node.children)
            own_match = not query or query in " ".join(terms).casefold()
            child_matches = [visit(item.child(i)) for i in range(item.childCount())]
            visible = own_match or any(child_matches)
            item.setHidden(not visible)
            if query and any(child_matches):
                item.setExpanded(True)
            return visible

        visit(self._items[""])

    def _link(self, title, path, *, breadcrumb=False):
        button = QPushButton(title)
        button.setObjectName("breadcrumb" if breadcrumb else "module_link")
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.clicked.connect(lambda: self.select_module(path))
        return button

    def _make_page(self, node):
        page = QWidget()
        page.setObjectName("module_page")
        layout = QVBoxLayout(page)
        layout.setContentsMargins(24, 20, 24, 24)
        layout.setSpacing(12)
        spec = self._presentations[node.path]
        if node.path:
            parent = self._parents[node.path]
            parent_title = self._presentations[parent].title if parent else "Overview"
            layout.addWidget(self._link(f"‹  {parent_title}", parent, breadcrumb=True))
            layout.addWidget(_badge(spec), alignment=Qt.AlignmentFlag.AlignLeft)
        layout.addWidget(_label(
            spec.title if node.path else self._title, name="module_title",
        ))
        description = spec.description if node.path else self._description
        if description:
            layout.addWidget(_label(description, muted=True))
        if node.path and self._parents[node.path]:
            parent = self._presentations[self._parents[node.path]]
            relationship = (
                f"Item {int(node.name) + 1} in {parent.title}"
                if node.name.isdecimal() else f"{humanize(node.name)} input of {parent.title}"
            )
            layout.addWidget(_label(relationship, muted=True))
        scalars = [child for child in node.children if child.kind not in ("group", "sequence")]
        groups = [child for child in node.children if child.kind in ("group", "sequence")]
        if scalars:
            layout.addWidget(_label("Parameters", name="section_title"))
            frame = QFrame()
            frame.setObjectName("parameter_card")
            form = QFormLayout(frame)
            form.setContentsMargins(16, 16, 16, 16)
            form.setVerticalSpacing(12)
            form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
            form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
            for child in scalars:
                label = _label(child.label)
                label.setToolTip(child.description)
                editor = self._editor(child)
                label.setBuddy(self.editors.get(child.path, editor))
                form.addRow(label, editor)
            layout.addWidget(frame)
        if groups:
            layout.addWidget(_label(
                "Modules" if not node.path else "Included modules", name="section_title",
            ))
            for child in groups:
                layout.addWidget(self._module_card(child))
        if not scalars and not groups:
            layout.addWidget(_label("No declared parameters.", muted=True))
        connections = [
            edge for edge in self.presentation.connections
            if not node.path or node.path in (edge.source, edge.target)
        ]
        if connections:
            layout.addWidget(_label("Connections", name="section_title"))
            for edge in connections:
                row = QHBoxLayout()
                row.addWidget(self._link(self._presentations[edge.source].title, edge.source))
                row.addWidget(_label(f"→  {edge.label}  →", muted=True), 1)
                row.addWidget(self._link(self._presentations[edge.target].title, edge.target))
                layout.addLayout(row)
        layout.addStretch(1)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(page)
        return scroll

    def _module_card(self, node):
        spec = self._presentations[node.path]
        card = QFrame()
        card.setObjectName("module_card")
        card.setStyleSheet(
            f"QFrame#module_card {{ border-left: 3px solid {ROLE_COLORS[spec.role]}; }}"
        )
        layout = QVBoxLayout(card)
        layout.setContentsMargins(14, 10, 14, 12)
        layout.setSpacing(3)
        header = QHBoxLayout()
        header.addWidget(self._link(f"{spec.title}  ›", node.path), 1)
        header.addWidget(_badge(spec))
        layout.addLayout(header)
        if spec.description:
            layout.addWidget(_label(spec.description, muted=True))
        inputs = sum(child.editable and child.kind not in ("group", "sequence")
                     for child in node.children)
        modules = sum(child.kind in ("group", "sequence") for child in node.children)
        summary = f"{inputs} editable parameters · {modules} included modules"
        if not node.editable:
            summary = "Read-only reference · " + summary
        layout.addWidget(_label(summary, muted=True))
        return card

    def _edited(self, path):
        editor = self.editors[path]
        if editor.property("invalid"):
            editor.setProperty("invalid", False)
            editor.style().unpolish(editor)
            editor.style().polish(editor)
        self.changed.emit(path)

    def _editor(self, node):
        if not node.editable:
            label = _label(display_value(node) or "None", muted=True)
            label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            label.setToolTip(
                "Read-only: declared constant, derived field, or unsupported editor type"
            )
            return label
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
        editor.setAccessibleName(node.label)
        editor.setToolTip(node.description)
        signal.connect(lambda _value, path=node.path: self._edited(path))
        self.editors[node.path] = editor
        if node.optional:
            container = QWidget()
            row = QHBoxLayout(container)
            row.setContentsMargins(0, 0, 0, 0)
            enabled = QCheckBox("Set")
            enabled.setObjectName(f"{node.path}.enabled")
            enabled.setAccessibleName(f"Set {node.label}")
            enabled.setChecked(node.value is not None)
            editor.setEnabled(enabled.isChecked())
            enabled.toggled.connect(editor.setEnabled)
            enabled.toggled.connect(lambda _value, path=node.path: self._edited(path))
            row.addWidget(enabled)
            row.addWidget(editor, 1)
            self._readers[node.path] = lambda: read() if enabled.isChecked() else None
            return container
        self._readers[node.path] = read
        return editor

    def focus_error(self, message):
        """Reveal an invalid input even when its module is not currently selected."""
        paths = sorted((*self.editors, *self.modules), key=len, reverse=True)
        for path in paths:
            if path and message.startswith(f"{path}:"):
                module_path = path if path in self.modules else path.rpartition(".")[0]
                self.select_module(module_path)
                if path in self.editors:
                    editor = self.editors[path]
                    editor.setProperty("invalid", True)
                    editor.style().unpolish(editor)
                    editor.style().polish(editor)
                    editor.setFocus()
                    self.stack.currentWidget().ensureWidgetVisible(editor)
                return

    def snapshot(self):
        return self.binding.snapshot({path: read() for path, read in self._readers.items()})
