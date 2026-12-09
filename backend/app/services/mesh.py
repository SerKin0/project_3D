"""Разбор STL / OBJ / 3MF и геометрическая оценка модели.

Точный расход пластика определяется слайсером; здесь — оценка для
мгновенного расчёта стоимости до печати.
"""

import io
import math
import struct
import zipfile
from dataclasses import dataclass, field
from xml.etree import ElementTree as ET

MAX_EDGE_TRIANGLES = 120_000
SHELL_FRACTION = 0.18
SUPPORTED_EXTENSIONS = {".stl", ".obj", ".3mf"}

_UNITS = {"micron": 0.001, "millimeter": 1.0, "centimeter": 10.0, "inch": 25.4, "foot": 304.8, "meter": 1000.0}


class MeshParseError(ValueError):
    """Файл не удалось разобрать как меш."""


@dataclass(slots=True)
class MeshColor:
    hex: str
    name: str
    share: float
    triangles: int
    area_mm2: float
    volume_mm3: float | None


@dataclass(slots=True)
class MeshInfo:
    volume_mm3: float
    surface_mm2: float
    bbox: tuple[float, float, float]
    triangles: int
    watertight: bool | None
    colors: list[MeshColor] = field(default_factory=list)


class _ColorStats:
    __slots__ = ("hex", "name", "triangles", "area", "volume")

    def __init__(self, hex_value: str, name: str) -> None:
        self.hex = hex_value
        self.name = name
        self.triangles = 0
        self.area = 0.0
        self.volume = 0.0

    def add(self, signed_volume: float, area: float, name: str = "") -> None:
        if not self.name and name:
            self.name = name
        self.volume += signed_volume
        self.area += area
        self.triangles += 1


class _Accumulator:
    __slots__ = ("volume", "area", "minimum", "maximum", "triangles", "edges", "colors")

    def __init__(self) -> None:
        self.volume = 0.0
        self.area = 0.0
        self.minimum = [float("inf")] * 3
        self.maximum = [float("-inf")] * 3
        self.triangles = 0
        self.edges: dict[tuple[int, ...], int] | None = {}
        self.colors: dict[str, _ColorStats] = {}

    def add_triangle(self, a, b, c, color: tuple[str, str] | None = None) -> None:
        ax, ay, az = a
        bx, by, bz = b
        cx, cy, cz = c

        signed_volume = (
            ax * (by * cz - bz * cy)
            - ay * (bx * cz - bz * cx)
            + az * (bx * cy - by * cx)
        )
        self.volume += signed_volume

        ux, uy, uz = bx - ax, by - ay, bz - az
        vx, vy, vz = cx - ax, cy - ay, cz - az
        nx, ny, nz = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
        area = 0.5 * math.sqrt(nx * nx + ny * ny + nz * nz)
        if area <= 1e-9:
            return
        self.area += area

        if color is not None:
            stats = self.colors.get(color[0])
            if stats is None:
                stats = _ColorStats(color[0], color[1])
                self.colors[color[0]] = stats
            stats.add(signed_volume, area, color[1])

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

    def _color_shares(self) -> list[MeshColor]:
        if not self.colors:
            return []

        signed_total = self.volume
        signed_values = {key: stats.volume for key, stats in self.colors.items()}
        area_total = self.area
        triangle_total = self.triangles

        volumes_ok = signed_total > 1e-9 and all(value >= -1e-6 for value in signed_values.values())
        areas_ok = area_total > 1e-9

        colors: list[MeshColor] = []
        for key, stats in self.colors.items():
            if stats.triangles == 0:
                continue
            if volumes_ok:
                share = signed_values[key] / signed_total
            elif areas_ok:
                share = stats.area / area_total
            else:
                share = stats.triangles / max(1, triangle_total)
            colors.append(
                MeshColor(
                    hex=key,
                    name=stats.name,
                    share=round(max(0.0, min(1.0, share)), 4),
                    triangles=stats.triangles,
                    area_mm2=round(stats.area, 3),
                    volume_mm3=round(abs(stats.volume) / 6.0, 3),
                )
            )

        colors.sort(key=lambda item: (item.share, item.area_mm2, item.triangles), reverse=True)
        return colors

    def finish(self) -> MeshInfo:
        volume = abs(self.volume) / 6.0
        size = tuple(round(self.maximum[i] - self.minimum[i], 3) for i in range(3))
        if self.triangles == 0:
            raise MeshParseError("В файле не найдено ни одного треугольника")
        if not all(math.isfinite(value) for value in size):
            raise MeshParseError("Не удалось определить габариты модели")
        if any(value <= 0 for value in size):
            raise MeshParseError("Габариты модели нулевые. Проверьте файл")
        if volume < 1e-3:
            raise MeshParseError("Объём модели близок к нулю: вероятно, меш не замкнут")

        watertight: bool | None = None
        if self.edges is not None:
            watertight = all(count == 2 for count in self.edges.values())

        return MeshInfo(
            volume_mm3=round(volume, 3),
            surface_mm2=round(self.area, 3),
            bbox=size,
            triangles=self.triangles,
            watertight=watertight,
            colors=self._color_shares(),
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


def _local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].lower()


def _children(element: ET.Element, name: str) -> list[ET.Element]:
    return [child for child in element if _local_name(child.tag) == name]


def _as_int(raw: str | None) -> int | None:
    if raw is None:
        return None
    try:
        return int(raw)
    except (TypeError, ValueError):
        return None


def _normalize_hex(raw: str | None) -> str | None:
    if not raw:
        return None
    value = raw.strip().lstrip("#")
    if len(value) not in (6, 8):
        return None
    try:
        int(value[:6], 16)
    except ValueError:
        return None
    return f"#{value[:6].lower()}"


@dataclass(slots=True)
class _Object3mf:
    vertices: list[tuple[float, float, float]]
    triangles: list[tuple[int, int, int, str | None, int | None]]
    components: list[tuple[str, list[float] | None, str | None, int | None]]
    pid: str | None
    pindex: int | None


def _model_path(archive: zipfile.ZipFile, infos: list[zipfile.ZipInfo]) -> str | None:
    rels = next((info for info in infos if info.filename.lower() == "_rels/.rels"), None)
    if rels is not None:
        try:
            rel_root = ET.fromstring(archive.read(rels))
        except (ET.ParseError, KeyError, OSError):
            rel_root = None
        if rel_root is not None:
            for relation in rel_root:
                if _local_name(relation.tag) != "relationship":
                    continue
                relation_type = (relation.get("Type") or "").lower()
                if not relation_type.endswith("/3dmodel"):
                    continue
                target = (relation.get("Target") or "").replace("\\", "/").lstrip("/")
                if target:
                    return target
    models = [info.filename for info in infos if info.filename.lower().endswith(".model")]
    return models[0] if models else None


def _read_colors(root: ET.Element) -> dict[str, list[dict[str, str]]]:
    resources: dict[str, list[dict[str, str]]] = {}
    for element in root.iter():
        name = _local_name(element.tag)
        if name == "basematerials":
            resource_id = element.get("id")
            if not resource_id:
                continue
            resources[resource_id] = [
                {
                    "hex": _normalize_hex(base.get("displaycolor")) or "",
                    "name": (base.get("name") or "").strip()[:120],
                }
                for base in _children(element, "base")
            ]
        elif name == "colorgroup":
            resource_id = element.get("id")
            if not resource_id:
                continue
            resources[resource_id] = [
                {"hex": _normalize_hex(color.get("color")) or "", "name": ""}
                for color in _children(element, "color")
            ]
    return resources


def _read_objects(root: ET.Element, scale: float) -> dict[str, _Object3mf]:
    objects: dict[str, _Object3mf] = {}
    for element in root.iter():
        if _local_name(element.tag) != "object":
            continue
        object_id = element.get("id")
        if not object_id:
            continue

        vertices: list[tuple[float, float, float]] = []
        triangles: list[tuple[int, int, int, str | None, int | None]] = []
        components: list[tuple[str, list[float] | None, str | None, int | None]] = []
        for node in element.iter():
            name = _local_name(node.tag)
            if name == "vertex":
                try:
                    vertices.append(
                        (
                            float(node.get("x", 0)) * scale,
                            float(node.get("y", 0)) * scale,
                            float(node.get("z", 0)) * scale,
                        )
                    )
                except (TypeError, ValueError):
                    vertices.append((0.0, 0.0, 0.0))
            elif name == "triangle":
                v1 = _as_int(node.get("v1"))
                v2 = _as_int(node.get("v2"))
                v3 = _as_int(node.get("v3"))
                if v1 is None or v2 is None or v3 is None:
                    continue
                triangles.append((v1, v2, v3, node.get("pid"), _as_int(node.get("p1"))))
            elif name == "component":
                child_id = node.get("objectid")
                if not child_id:
                    continue
                components.append(
                    (
                        child_id,
                        _parse_transform(node.get("transform")),
                        node.get("pid"),
                        _as_int(node.get("pindex")),
                    )
                )

        objects[object_id] = _Object3mf(
            vertices=vertices,
            triangles=triangles,
            components=components,
            pid=element.get("pid"),
            pindex=_as_int(element.get("pindex")),
        )
    return objects


def parse_3mf(data: bytes) -> MeshInfo:
    try:
        archive = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile as error:
        raise MeshParseError("3MF повреждён: это не ZIP-архив") from error

    with archive:
        infos = archive.infolist()
        if sum(info.file_size for info in infos) > 400 * 1024 * 1024:
            raise MeshParseError("3MF слишком большой после распаковки")
        entry = _model_path(archive, infos)
        if entry is None:
            raise MeshParseError("В 3MF не найден файл *.model")
        try:
            payload = archive.read(entry)
        except KeyError:
            fallback = next(
                (info.filename for info in infos if info.filename.lower().endswith(".model")),
                None,
            )
            if fallback is None:
                raise MeshParseError("В 3MF не найден файл *.model") from None
            try:
                payload = archive.read(fallback)
            except KeyError as error:
                raise MeshParseError("Не удалось прочитать модель внутри 3MF") from error
        try:
            root = ET.fromstring(payload)
        except ET.ParseError as error:
            raise MeshParseError("Не удалось разобрать XML внутри 3MF") from error

    unit = (root.get("unit") or "millimeter").lower()
    scale = _UNITS.get(unit, 1.0)
    resources = _read_colors(root)
    objects = _read_objects(root, scale)
    if not objects:
        raise MeshParseError("3MF не содержит объектов")

    acc = _Accumulator()

    def resolve(pid: str | None, index: int | None) -> tuple[str, str] | None:
        if not pid:
            return None
        entries = resources.get(pid)
        if not entries:
            return None
        position = 0 if index is None else index
        if position < 0 or position >= len(entries):
            return None
        entry_color = entries[position]
        if not entry_color["hex"]:
            return None
        return entry_color["hex"], entry_color["name"]

    def emit(
        object_id: str,
        matrix: list[float] | None,
        default_pid: str | None = None,
        default_index: int | None = None,
        depth: int = 0,
    ) -> None:
        if depth > 12:
            return
        item = objects.get(object_id)
        if item is None:
            return

        object_pid = default_pid or item.pid
        object_index = default_index if default_index is not None else item.pindex
        vertices = item.vertices
        for v1, v2, v3, triangle_pid, triangle_index in item.triangles:
            if not (0 <= v1 < len(vertices) and 0 <= v2 < len(vertices) and 0 <= v3 < len(vertices)):
                continue
            color = resolve(
                triangle_pid or object_pid,
                triangle_index if triangle_index is not None else object_index,
            )
            acc.add_triangle(
                _apply(matrix, vertices[v1]),
                _apply(matrix, vertices[v2]),
                _apply(matrix, vertices[v3]),
                color,
            )

        for child_id, child_matrix, child_pid, child_index in item.components:
            combined = (
                _compose(matrix, child_matrix)
                if matrix and child_matrix
                else matrix or child_matrix
            )
            emit(child_id, combined, child_pid, child_index, depth + 1)

    build = next((child for child in root if _local_name(child.tag) == "build"), None)
    build_items = [
        item
        for item in (_children(build, "item") if build is not None else [])
        if item.get("printable", "1") != "0"
    ]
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
