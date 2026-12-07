from __future__ import annotations

import csv
import json
from collections.abc import Mapping
from dataclasses import asdict, is_dataclass
from pathlib import Path
from typing import Any, Literal, Optional, Union

import numpy as np


FileExtension = Literal["json", "npz", "csv"]

_SUPPORTED_EXTENSIONS = {".json", ".npz", ".csv"}


def file_save(
    data: Any,
    path: Union[str, Path],
    *,
    extension: Optional[Union[FileExtension, str]] = None,
    overwrite: bool = False,
) -> Path:
    """Save data as JSON, NPZ, or CSV.

    If neither ``path`` nor ``extension`` specifies a format, JSON is used for
    ordinary Python data and dataclasses, while NPZ is used for NumPy arrays or
    objects containing NumPy arrays. CSV must be selected explicitly.

    Parameters
    ----------
    data
        Data to save.
    path
        Destination filename. The parent directory is created when necessary.
    extension
        Optional format: ``"json"``, ``"npz"``, or ``"csv"``. A leading dot
        is accepted. If ``path`` already has an extension, both must agree.
    overwrite
        Allow replacing an existing file.

    Returns
    -------
    pathlib.Path
        Final path, including an automatically added extension.
    """

    file_path, selected_extension = _resolve_save_path(
        data=data,
        path=path,
        extension=extension,
    )

    if file_path.exists():
        if file_path.is_dir():
            raise IsADirectoryError(f"Path is a directory: {file_path}")
        if not overwrite:
            raise FileExistsError(
                f"File already exists: {file_path}. "
                "Pass overwrite=True to replace it."
            )

    file_path.parent.mkdir(parents=True, exist_ok=True)

    if selected_extension == ".json":
        _save_json(data, file_path, overwrite=overwrite)
    elif selected_extension == ".npz":
        _save_npz(data, file_path, overwrite=overwrite)
    else:
        _save_csv(data, file_path, overwrite=overwrite)

    return file_path


def file_load(
    path: Union[str, Path],
    *,
    extension: Optional[Union[FileExtension, str]] = None,
) -> Any:
    """Load data from a JSON, NPZ, or CSV file.

    JSON returns ordinary Python data. NPZ and CSV return dictionaries whose
    keys are array or column names and whose values are NumPy arrays. A NumPy
    array saved directly to NPZ is available under the key ``"data"``.
    """

    file_path, selected_extension = _resolve_load_path(
        path=path,
        extension=extension,
    )

    if not file_path.exists():
        raise FileNotFoundError(f"File does not exist: {file_path}")
    if file_path.is_dir():
        raise IsADirectoryError(f"Path is a directory: {file_path}")

    if selected_extension == ".json":
        return _load_json(file_path)
    if selected_extension == ".npz":
        return _load_npz(file_path)
    return _load_csv(file_path)



def file_report(
    data: Any,
    *,
    max_depth: int = 3,
    max_items: int = 20,
) -> None:
    """Print the structure of data returned by file_load."""

    if max_depth < 0:
        raise ValueError("max_depth must be non-negative")

    if max_items <= 0:
        raise ValueError("max_items must be positive")

    def report_item(name, value, depth):
        indent = "  " * depth

        if isinstance(value, np.ndarray):
            print(
                f"{indent}{name}: ndarray, "
                f"shape={value.shape}, dtype={value.dtype}"
            )
            return

        if is_dataclass(value) and not isinstance(value, type):
            value = asdict(value)

        if isinstance(value, Mapping):
            print(
                f"{indent}{name}: {type(value).__name__}, "
                f"{len(value)} entries"
            )

            if depth >= max_depth:
                if value:
                    print(f"{indent}  ...")
                return

            items = list(value.items())

            for key, item in items[:max_items]:
                report_item(str(key), item, depth + 1)

            remaining = len(items) - max_items

            if remaining > 0:
                print(f"{indent}  ... {remaining} more entries")

            return

        if isinstance(value, (list, tuple)):
            if not value:
                print(
                    f"{indent}{name}: "
                    f"{type(value).__name__}, length=0"
                )
                return

            array = np.asarray(value)

            print(
                f"{indent}{name}: {type(value).__name__}, "
                f"shape={array.shape}, dtype={array.dtype}"
            )
            return

        if isinstance(value, np.generic):
            value = value.item()

        representation = repr(value)

        if len(representation) > 80:
            representation = f"{representation[:77]}..."

        print(
            f"{indent}{name}: "
            f"{type(value).__name__} = {representation}"
        )

    print("\n--- File Data Structure ---")
    report_item("data", data, 0)
    print("---\n")


def _resolve_save_path(
    *,
    data: Any,
    path: Union[str, Path],
    extension: Optional[str],
) -> tuple[Path, str]:
    file_path = Path(path)
    requested_extension = _normalize_extension(extension)
    path_extension = file_path.suffix.lower()

    if requested_extension is not None:
        if path_extension and path_extension != requested_extension:
            raise ValueError(
                f"Path extension {file_path.suffix!r} conflicts with "
                f"extension {requested_extension!r}."
            )

        if not path_extension:
            file_path = file_path.with_suffix(requested_extension)

        return file_path, requested_extension

    if path_extension:
        _check_supported_extension(path_extension)
        return file_path, path_extension

    inferred_extension = _infer_extension(data)
    return file_path.with_suffix(inferred_extension), inferred_extension


def _resolve_load_path(
    *,
    path: Union[str, Path],
    extension: Optional[str],
) -> tuple[Path, str]:
    file_path = Path(path)
    requested_extension = _normalize_extension(extension)
    path_extension = file_path.suffix.lower()

    if requested_extension is not None:
        if path_extension and path_extension != requested_extension:
            raise ValueError(
                f"Path extension {file_path.suffix!r} conflicts with "
                f"extension {requested_extension!r}."
            )

        if not path_extension:
            file_path = file_path.with_suffix(requested_extension)

        return file_path, requested_extension

    if not path_extension:
        raise ValueError(
            "Cannot determine the file format. Add an extension to path or "
            "provide extension='json', 'npz', or 'csv'."
        )

    _check_supported_extension(path_extension)
    return file_path, path_extension


def _normalize_extension(extension: Optional[str]) -> Optional[str]:
    if extension is None:
        return None

    normalized = f".{str(extension).lower().lstrip('.')}"
    _check_supported_extension(normalized)
    return normalized


def _check_supported_extension(extension: str) -> None:
    if extension not in _SUPPORTED_EXTENSIONS:
        supported = ", ".join(sorted(_SUPPORTED_EXTENSIONS))
        raise ValueError(
            f"Unsupported file extension {extension!r}. "
            f"Supported extensions are: {supported}."
        )


def _infer_extension(data: Any) -> str:
    if isinstance(data, np.ndarray) or _contains_numpy_array(data):
        return ".npz"
    return ".json"


def _contains_numpy_array(value: Any) -> bool:
    if isinstance(value, np.ndarray):
        return True

    if is_dataclass(value) and not isinstance(value, type):
        return _contains_numpy_array(asdict(value))

    if isinstance(value, Mapping):
        return any(_contains_numpy_array(item) for item in value.values())

    if isinstance(value, (list, tuple)):
        return any(_contains_numpy_array(item) for item in value)

    return False


def _save_json(data: Any, path: Path, *, overwrite: bool) -> None:
    text = json.dumps(
        data,
        default=_json_default,
        indent=2,
        ensure_ascii=False,
        allow_nan=False,
    )

    mode = "w" if overwrite else "x"
    with path.open(mode, encoding="utf-8") as file:
        file.write(text)
        file.write("\n")


def _load_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as file:
        return json.load(file)


def _json_default(value: Any) -> Any:
    if is_dataclass(value) and not isinstance(value, type):
        return asdict(value)
    if isinstance(value, np.ndarray):
        return value.tolist()
    if isinstance(value, np.generic):
        return value.item()
    if isinstance(value, Path):
        return str(value)

    raise TypeError(
        f"Object of type {type(value).__name__} is not JSON serializable."
    )


def _save_npz(data: Any, path: Path, *, overwrite: bool) -> None:
    arrays = _prepare_npz_data(data)
    mode = "wb" if overwrite else "xb"

    with path.open(mode) as file:
        np.savez_compressed(file, **arrays)


def _load_npz(path: Path) -> dict[str, Any]:
    with np.load(path, allow_pickle=False) as archive:
        return {
            name: _unbox_numpy_scalar(archive[name].copy())
            for name in archive.files
        }


def _prepare_npz_data(data: Any) -> dict[str, np.ndarray]:
    if isinstance(data, np.ndarray):
        items: Mapping[str, Any] = {"data": data}
    elif is_dataclass(data) and not isinstance(data, type):
        items = asdict(data)
    elif isinstance(data, Mapping):
        items = data
    else:
        raise TypeError(
            "NPZ data must be a NumPy array, a mapping, or a dataclass."
        )

    if not items:
        raise ValueError("Cannot save an empty mapping as NPZ.")

    arrays: dict[str, np.ndarray] = {}

    for name, value in items.items():
        if not isinstance(name, str):
            raise TypeError("NPZ keys must be strings.")
        if not name or any(character in name for character in "/\\"):
            raise ValueError(
                f"Invalid NPZ key {name!r}. Keys must be non-empty and cannot "
                "contain path separators."
            )

        array = np.asarray(value)

        if array.dtype.hasobject:
            raise TypeError(
                f"NPZ value {name!r} requires an object array. "
                "Nested mappings and arbitrary Python objects are not supported."
            )

        arrays[name] = array

    return arrays


def _unbox_numpy_scalar(value: np.ndarray) -> Any:
    if value.ndim == 0:
        return value.item()
    return value


def _save_csv(data: Any, path: Path, *, overwrite: bool) -> None:
    columns = _prepare_csv_columns(data)
    names = list(columns)
    row_count = len(columns[names[0]])
    mode = "w" if overwrite else "x"

    with path.open(mode, encoding="utf-8", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(names)

        for index in range(row_count):
            writer.writerow(
                _csv_scalar(columns[name][index])
                for name in names
            )


def _load_csv(path: Path) -> dict[str, np.ndarray]:
    with path.open("r", encoding="utf-8", newline="") as file:
        reader = csv.DictReader(file)

        if reader.fieldnames is None:
            raise ValueError(f"CSV file has no header: {path}")
        if len(reader.fieldnames) != len(set(reader.fieldnames)):
            raise ValueError(f"CSV header contains duplicate column names: {path}")

        columns: dict[str, list[str]] = {
            name: [] for name in reader.fieldnames
        }

        for row in reader:
            for name in reader.fieldnames:
                columns[name].append(row[name])

    return {
        name: _parse_csv_column(values)
        for name, values in columns.items()
    }


def _prepare_csv_columns(data: Any) -> dict[str, np.ndarray]:
    if is_dataclass(data) and not isinstance(data, type):
        data = asdict(data)

    if isinstance(data, np.ndarray):
        if data.ndim == 1:
            items: Mapping[str, Any] = {"data": data}
        elif data.ndim == 2:
            items = {
                f"column_{index}": data[:, index]
                for index in range(data.shape[1])
            }
        else:
            raise ValueError("CSV arrays must be one- or two-dimensional.")
    elif isinstance(data, Mapping):
        items = data
    else:
        raise TypeError(
            "CSV data must be a NumPy array, a mapping, or a dataclass."
        )

    if not items:
        raise ValueError("Cannot save CSV data without columns.")

    columns: dict[str, np.ndarray] = {}
    expected_length: Optional[int] = None

    for name, value in items.items():
        if not isinstance(name, str) or not name:
            raise TypeError("CSV column names must be non-empty strings.")

        column = np.asarray(value)

        if column.ndim != 1:
            raise ValueError(
                f"CSV column {name!r} must be one-dimensional, "
                f"got shape {column.shape}."
            )
        if column.dtype.hasobject:
            raise TypeError(
                f"CSV column {name!r} contains arbitrary Python objects."
            )
        if np.issubdtype(column.dtype, np.complexfloating):
            raise TypeError(
                f"CSV column {name!r} contains complex numbers. Use NPZ instead."
            )

        if expected_length is None:
            expected_length = len(column)
        elif len(column) != expected_length:
            raise ValueError("All CSV columns must have the same length.")

        columns[name] = column

    return columns


def _csv_scalar(value: Any) -> Any:
    if isinstance(value, np.generic):
        return value.item()
    return value


def _parse_csv_column(values: list[str]) -> np.ndarray:
    try:
        return np.asarray([int(value) for value in values], dtype=int)
    except ValueError:
        pass

    try:
        return np.asarray([float(value) for value in values], dtype=float)
    except ValueError:
        return np.asarray(values, dtype=str)


__all__ = [
    "file_save",
    "file_load",
    "file_report",
]
