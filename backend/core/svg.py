"""Validate and serialize the static SVG vocabulary supported by uploaded badges."""
import re
from xml.etree import ElementTree as ET

from defusedxml import ElementTree as SafeET
from defusedxml.common import DefusedXmlException

MAX_SVG_BYTES = 256 * 1024
_NS = "{http://www.w3.org/2000/svg}"
_DRAW = {"g", "rect", "circle", "ellipse", "line", "polygon", "polyline", "path", "text"}
_METADATA = {"title", "desc"}
_GRADIENTS = {"linearGradient", "radialGradient"}
_CHILDREN = {
    "svg": _DRAW | _METADATA | {"defs"}, "g": _DRAW | _METADATA,
    "defs": _GRADIENTS | {"filter"}, "filter": {"feDropShadow"},
    "linearGradient": {"stop"}, "radialGradient": {"stop"},
    "text": _METADATA | {"tspan"}, "tspan": {"tspan"},
}
_DRAW_ATTRS = {"fill", "fill-rule", "fill-opacity", "stroke", "stroke-width", "stroke-opacity",
               "stroke-linecap", "stroke-linejoin", "stroke-dasharray", "opacity", "filter", "transform"}
_FONT_ATTRS = {"font-family", "font-size", "font-weight", "text-anchor", "letter-spacing"}
_ATTRS = {
    "svg": {"viewBox", "width", "height", "version", "role", "aria-label"},
    "defs": set(), "title": set(), "desc": set(), "g": set(),
    "rect": {"x", "y", "width", "height", "rx", "ry"}, "circle": {"cx", "cy", "r"},
    "ellipse": {"cx", "cy", "rx", "ry"}, "line": {"x1", "x2", "y1", "y2"},
    "path": {"d"}, "polygon": {"points"}, "polyline": {"points"},
    "linearGradient": {"x1", "x2", "y1", "y2", "gradientUnits"},
    "radialGradient": {"cx", "cy", "r", "fx", "fy", "gradientUnits"},
    "stop": {"offset", "stop-color", "stop-opacity"},
    "text": {"x", "y", "dx", "dy"} | _FONT_ATTRS, "tspan": {"x", "y", "dx", "dy"} | _FONT_ATTRS,
    "filter": {"x", "y", "width", "height"},
    "feDropShadow": {"dx", "dy", "stdDeviation", "flood-color", "flood-opacity"},
}
_NUMBER = r"[-+]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][-+]?[0-9]{1,2})?"
_REFERENCE = re.compile(r"url\(#([A-Za-z_][\w.-]{0,63})\)", re.ASCII)
_ID = re.compile(r"[A-Za-z_][\w.-]{0,63}", re.ASCII)
_COLOR = re.compile(r"(?:#[A-Fa-f0-9]{3,8}|[A-Za-z]{1,22}|rgba?\([0-9.,%\s]+\))")
_ENUM = {
    "fill-rule": {"evenodd", "nonzero"}, "stroke-linecap": {"butt", "round", "square"},
    "stroke-linejoin": {"arcs", "bevel", "miter", "round"}, "text-anchor": {"start", "middle", "end"},
    "gradientUnits": {"userSpaceOnUse", "objectBoundingBox"}, "version": {"1.0", "1.1", "2.0"},
    "role": {"img", "presentation"}, "font-weight": {"normal", "bold", *(str(x) for x in range(100, 1000, 100))},
}
_TRANSFORM = re.compile(r"(?:(?:translate|scale|rotate|skewX|skewY|matrix)\([0-9eE+.,\s-]+\)[\s,]*)+")


def _valid_attribute(tag, key, value):
    if key == "id":
        return _ID.fullmatch(value)
    if key == "aria-label":
        return len(value) <= 150
    if key in _ENUM:
        return value in _ENUM[key]
    if key in {"fill", "stroke", "stop-color", "flood-color"}:
        return _COLOR.fullmatch(value)
    if key == "filter":
        return value == "none"
    if key == "font-family":
        return re.fullmatch(r"""[A-Za-z0-9 _,'"\-]{1,150}""", value)
    if key == "d":
        return len(value) <= 8192 and re.fullmatch(r"[MmZzLlHhVvCcSsQqTtAa0-9eE+. ,\s-]+", value)
    if key == "transform":
        return len(value) <= 256 and _TRANSFORM.fullmatch(value)
    if key in {"points", "viewBox", "stroke-dasharray"}:
        if len(value) > 8192:
            return False
        values = re.split(r"[\s,]+", value.strip())
        return ((key != "viewBox" or len(values) == 4)
                and all(re.fullmatch(_NUMBER, n) and abs(float(n)) <= 8192 for n in values))
    scalar = re.fullmatch(f"({_NUMBER})(%|px)?", value)
    if not scalar:
        return False
    maximum = 16 if key == "stdDeviation" else 8192
    if tag == "filter":
        maximum = 200 if scalar.group(2) == "%" else 2
    return abs(float(scalar.group(1))) <= maximum


def static_svg(raw: bytes) -> bytes:
    if len(raw) > MAX_SVG_BYTES:
        raise ValueError("SVG acima de 256 KiB.")
    try:
        root = SafeET.fromstring(raw, forbid_dtd=True, forbid_entities=True, forbid_external=True)
    except (ET.ParseError, DefusedXmlException, ValueError, LookupError) as exc:
        raise ValueError("Documento SVG inválido.") from exc
    if root.tag != _NS + "svg":
        raise ValueError("Elemento raiz SVG inválido.")

    count = 0
    shadow_count = 0
    ids = {}
    references = []
    pending = [(root, 0)]
    while pending:
        node, depth = pending.pop()
        count += 1
        tag = node.tag.removeprefix(_NS)
        if count > 512 or depth > 24 or not node.tag.startswith(_NS) or tag not in _ATTRS:
            raise ValueError("Elemento ou complexidade fora do perfil SVG estático.")
        if tag == "feDropShadow":
            shadow_count += 1
            if shadow_count > 4:
                raise ValueError("Muitos filtros de sombra.")
        allowed = _ATTRS[tag] | {"id"}
        if tag in _DRAW or tag in {"svg", "tspan"}:
            allowed |= _DRAW_ATTRS
        for key, value in node.attrib.items():
            if key not in allowed or len(value) > 8192 or (key == "id" and value in ids):
                raise ValueError("Atributo fora do perfil SVG estático.")
            target = _REFERENCE.fullmatch(value)
            if target and key in {"filter", "fill", "stroke"}:
                references.append((key, target.group(1)))
            elif not _valid_attribute(tag, key, value):
                raise ValueError("Valor de atributo fora do perfil SVG estático.")
            if key == "id":
                ids[value] = tag
        children = _CHILDREN.get(tag, _METADATA if tag in _DRAW else set())
        for child in node:
            if child.tag.removeprefix(_NS) not in children:
                raise ValueError("Estrutura fora do perfil SVG estático.")
            pending.append((child, depth + 1))
        # Only explicit, validated SVG nodes enter the output document.
        node.tag = tag

    for kind, target in references:
        expected = {"filter"} if kind == "filter" else _GRADIENTS
        if ids.get(target) not in expected:
            raise ValueError("Referência SVG local inválida.")
    root.set("xmlns", _NS[1:-1])
    return ET.tostring(root, encoding="utf-8")
