"""Разбор STL / OBJ / 3MF и геометрическая оценка модели.

Точный расход пластика определяется слайсером; здесь — оценка для
мгновенного расчёта стоимости до печати.
"""

import io
import math
import struct
import zipfile
from dataclasses import dataclass
from xml.etree import ElementTree as ET

MAX_EDGE_TRIANGLES = 120_000
SHELL_FRACTION = 0.18
SUPPORTED_EXTENSIONS = {".stl", ".obj", ".3mf"}

_CORE_NS = "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"
_UNITS = {"micron": 0.001, "millimeter": 1.0, "centimeter": 10.0, "inch": 25.4, "foot": 304.8, "meter": 1000.0}


class MeshParseError(ValueError):
    """Файл не удалось разобрать как меш."""


@dataclass(slots=True)
class MeshInfo:
    volume_mm3: float
    surface_mm2: float
    bbox: tuple[float, float, float]
    triangles: int
    watertight: bool | None


class _Accumulator:
    __slots__ = ("volume", "area", "minimum", "maximum", "triangles", "edges")

    def __init__(self) -> None:
        self.volume = 0.0
        self.area = 0.0
        self.minimum = [float("inf")] * 3
        self.maximum = [float("-inf")] * 3
        self.triangles = 0
        self.edges: dict[tuple[int, ...], int] | None = {}

    def add_triangle(self, a, b, c) -> None:
        ax, ay, az = a
        bx, by, bz = b
        cx, cy, cz = c

        self.volume += ax * (by * cz - bz * cy) - ay * (bx * cz - bz * cx) + az * (bx * cy - by * cx)

        ux, uy, uz = bx - ax, by - ay, bz - az
        vx, vy, vz = cx - ax, cy - ay, cz - az
        nx, ny, nz = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
        area = 0.5 * math.sqrt(nx * nx + ny * ny + nz * nz)
        if area <= 1e-9:
            return
        self.area += area

        for point in (a, b, c):
            for axis in range(3):
                value = point[axis]
                if value < self.minimum[axis]:
                    self.minimum[axis] = value
                if value > self.maximum[axis]:
                    self.maximum[axis] = value

        self.triangles += 1
        if self.edges is not None:
            if self.triangles > MAX_EDGE_TRIANGLES:
                self.edges = None
            else:
                for first, second in ((a, b), (b, c), (c, a)):
                    key = tuple(sorted((_edge_key(first), _edge_key(second))))
                    self.edges[key] = self.edges.get(key, 0) + 1

    def finish(self) -> MeshInfo:
        volume = abs(self.volume) / 6.0
        size = tuple(round(self.maximum[i] - self.minimum[i], 3) for i in range(3))
        if self.triangles == 0:
            raise MeshParseError("В файле не найдено ни одного треугольника")
        if not all(math.isfinite(value) for value in size):
            raise MeshParseError("Не удалось определить габариты модели")
        if any(value <= 0 for value in size):
            raise MeshParseError("Габариты модели нулевые — проверьте файл")
        if volume < 1e-3:
            raise MeshParseError("Объём модели близок к нулю — вероятно, меш не замкнут")

        watertight: bool | None = None
        if self.edges is not None:
            watertight = all(count == 2 for count in self.edges.values())

        return MeshInfo(
            volume_mm3=round(volume, 3),
            surface_mm2=round(self.area, 3),
            bbox=size,
            triangles=self.triangles,
            watertight=watertight,
        )


def _edge_key(point) -> tuple[int, int, int]:
    return (round(point[0] * 100), round(point[1] * 100), round(point[2] * 100))


def parse_mesh(data: bytes, ext: str) -> MeshInfo:
    ext = ext.lower()
    if ext == ".stl":
        return parse_stl(data)
    if ext == ".obj":
        return parse_obj(data)
    if ext == ".3mf":
        return parse_3mf(data)
    raise MeshParseError(f"Формат {ext or 'без расширения'} не поддерживается")


def parse_stl(data: bytes) -> MeshInfo:
    if len(data) < 15:
        raise MeshParseError("Файл слишком короткий для STL")

    binary = False
    if len(data) >= 84:
        (count,) = struct.unpack_from("<I", data, 80)
        if count > 0 and 84 + 50 * count <= len(data):
            binary = True

    # Бинарный STL может начинаться со слова "solid" в заголовке.
    if binary and data[:5].lower() == b"solid" and b"facet" in data[:2048].lower():
        binary = False

    return _parse_stl_binary(data) if binary else _parse_stl_ascii(data)


def _parse_stl_binary(data: bytes) -> MeshInfo:
    (count,) = struct.unpack_from("<I", data, 80)
    if count == 0:
        raise MeshParseError("STL не содержит треугольников")
    if 84 + 50 * count > len(data):
        raise MeshParseError("STL повреждён: заявленное число треугольников не совпадает с размером")

    acc = _Accumulator()
    view = memoryview(data)
    for offset in range(84, 84 + 50 * count, 50):
        record = struct.unpack_from("<12f", view, offset)
        acc.add_triangle(record[3:6], record[6:9], record[9:12])
    return acc.finish()


def _parse_stl_ascii(data: bytes) -> MeshInfo:
    text = data.decode("utf-8", errors="ignore")
    acc = _Accumulator()
    pending: list[tuple[float, float, float]] = []
    for line in text.splitlines():
        parts = line.strip().split()
        if len(parts) == 4 and parts[0].lower() == "vertex":
            try:
                pending.append((float(parts[1]), float(parts[2]), float(parts[3])))
            except ValueError:
                continue
            if len(pending) == 3:
                acc.add_triangle(pending[0], pending[1], pending[2])
                pending = []
    if not acc.triangles:
        raise MeshParseError("ASCII STL не содержит треугольников")
    return acc.finish()


def parse_obj(data: bytes) -> MeshInfo:
    text = data.decode("utf-8", errors="ignore")
    vertices: list[tuple[float, float, float]] = []
    acc = _Accumulator()
    for line in text.splitlines():
        parts = line.strip().split()
        if not parts:
            continue
        tag = parts[0].lower()
        if tag == "v" and len(parts) >= 4:
            try:
                vertices.append((float(parts[1]), float(parts[2]), float(parts[3])))
            except ValueError:
                continue
        elif tag == "f" and len(parts) >= 4:
            resolved: list[tuple[float, float, float]] = []
            ok = True
            for token in parts[1:]:
                try:
                    index = int(token.split("/")[0])
                except ValueError:
                    ok = False
                    break
                position = index - 1 if index > 0 else len(vertices) + index
                if position < 0 or position >= len(vertices):
                    ok = False
                    break
                resolved.append(vertices[position])
            if not ok or len(resolved) < 3:
                continue
            for i in range(1, len(resolved) - 1):
                acc.add_triangle(resolved[0], resolved[i], resolved[i + 1])
    if not acc.triangles:
        raise MeshParseError("OBJ не содержит треугольных граней")
    return acc.finish()


# --- 3MF ---------------------------------------------------------------


def _compose(parent: list[float], child: list[float]) -> list[float]:
    """result = parent ∘ child для матриц 3x4 (12 чисел, row-major)."""
    result = [0.0] * 12
    for row in range(3):
        for col in range(4):
            value = 0.0
            for k in range(3):
                value += parent[row * 4 + k] * child[k * 4 + col]
            if col == 3:
                value += parent[row * 4 + 3]
            result[row * 4 + col] = value
    return result


def _apply(matrix: list[float] | None, point: tuple[float, float, float]) -> tuple[float, float, float]:
    if matrix is None:
        return point
    x, y, z = point
    return (
        matrix[0] * x + matrix[1] * y + matrix[2] * z + matrix[3],
        matrix[4] * x + matrix[5] * y + matrix[6] * z + matrix[7],
        matrix[8] * x + matrix[9] * y + matrix[10] * z + matrix[11],
    )


def _parse_transform(raw: str | None) -> list[float] | None:
    if not raw:
        return None
    try:
        values = [float(part) for part in raw.replace(",", " ").split()]
    except ValueError:
        return None
    return values if len(values) == 12 else None


def parse_3mf(data: bytes) -> MeshInfo:
    try:
        archive = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile as error:
        raise MeshParseError("3MF повреждён: это не ZIP-архив") from error

    with archive:
        infos = archive.infolist()
        if sum(info.file_size for info in infos) > 400 * 1024 * 1024:
            raise MeshParseError("3MF слишком большой после распаковки")
        models = [info for info in infos if info.filename.lower().endswith(".model")]
        if not models:
            raise MeshParseError("В 3MF не найден файл *.model")
        try:
            root = ET.fromstring(archive.read(models[0]))
        except ET.ParseError as error:
            raise MeshParseError("Не удалось разобрать XML внутри 3MF") from error

    qname = lambda tag: f"{{{_CORE_NS}}}{tag}"  # noqa: E731
    unit = (root.get("unit") or "millimeter").lower()
    scale = _UNITS.get(unit, 1.0)

    objects: dict[str, tuple[list[tuple[float, float, float]], list[tuple[int, int, int]], list[ET.Element]]] = {}
    for obj in root.findall(f".//{qname('object')}"):
        object_id = obj.get("id")
        if not object_id:
            continue
        vertices = []
        for vertex in obj.findall(f".//{qname('vertex')}"):
            try:
                vertices.append((float(vertex.get("x", 0)) * scale, float(vertex.get("y", 0)) * scale, float(vertex.get("z", 0)) * scale))
            except (TypeError, ValueError):
                vertices.append((0.0, 0.0, 0.0))
        triangles = []
        for triangle in obj.findall(f".//{qname('triangle')}"):
            try:
                triangles.append((int(triangle.get("v1", -1)), int(triangle.get("v2", -1)), int(triangle.get("v3", -1))))
            except (TypeError, ValueError):
                continue
        components = list(obj.findall(f".//{qname('component')}"))
        objects[object_id] = (vertices, triangles, components)

    acc = _Accumulator()

    def emit(object_id: str, matrix: list[float] | None, depth: int = 0) -> None:
        if depth > 8:
            return
        item = objects.get(object_id)
        if item is None:
            return
        vertices, triangles, components = item
        for v1, v2, v3 in triangles:
            if 0 <= v1 < len(vertices) and 0 <= v2 < len(vertices) and 0 <= v3 < len(vertices):
                acc.add_triangle(
                    _apply(matrix, vertices[v1]),
                    _apply(matrix, vertices[v2]),
                    _apply(matrix, vertices[v3]),
                )
        for component in components:
            child_id = component.get("objectid")
            if not child_id:
                continue
            child_matrix = _parse_transform(component.get("transform"))
            combined = _compose(matrix, child_matrix) if matrix and child_matrix else matrix or child_matrix
            emit(child_id, combined, depth + 1)

    build_items = root.findall(f".//{qname('build')}/{qname('item')}")
    if build_items:
        for item in build_items:
            object_id = item.get("objectid")
            if object_id:
                emit(object_id, _parse_transform(item.get("transform")))
    else:
        for object_id in objects:
            emit(object_id, None)

    if not acc.triangles:
        raise MeshParseError("3MF не содержит полигональной геометрии")
    return acc.finish()


# --- оценки ------------------------------------------------------------


def estimate_weight_g(volume_mm3: float, density_g_cm3: float, infill_pct: int) -> float:
    fill = SHELL_FRACTION + (1.0 - SHELL_FRACTION) * max(0, min(100, infill_pct)) / 100.0
    return volume_mm3 / 1000.0 * density_g_cm3 * fill
