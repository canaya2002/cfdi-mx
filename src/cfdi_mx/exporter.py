"""Exportación de comprobantes a JSON, CSV y resúmenes por lote."""

from __future__ import annotations

import csv
import json
from dataclasses import fields, is_dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any, Iterable

from .models import Comprobante, Impuestos

CSV_COLUMNS = [
    "archivo",
    "uuid",
    "version",
    "serie",
    "folio",
    "fecha",
    "fecha_timbrado",
    "tipo_de_comprobante",
    "moneda",
    "tipo_cambio",
    "emisor_rfc",
    "emisor_nombre",
    "receptor_rfc",
    "receptor_nombre",
    "uso_cfdi",
    "subtotal",
    "descuento",
    "iva_trasladado",
    "total_trasladados",
    "isr_retenido",
    "iva_retenido",
    "total_retenidos",
    "total",
    "metodo_pago",
    "forma_pago",
]


def _plain(value: Any) -> Any:
    if isinstance(value, Decimal):
        return str(value)
    if is_dataclass(value) and not isinstance(value, type):
        return {f.name: _plain(getattr(value, f.name)) for f in fields(value)}
    if isinstance(value, (list, tuple)):
        return [_plain(v) for v in value]
    if isinstance(value, dict):
        return {k: _plain(v) for k, v in value.items()}
    return value


def to_dict(comprobante: Comprobante) -> dict[str, Any]:
    """Convierte un comprobante a un diccionario serializable (montos como texto)."""
    return _plain(comprobante)


def to_json(comprobantes: Comprobante | Iterable[Comprobante], indent: int | None = 2) -> str:
    """Serializa uno o varios comprobantes a JSON."""
    if isinstance(comprobantes, Comprobante):
        data: Any = to_dict(comprobantes)
    else:
        data = [to_dict(c) for c in comprobantes]
    return json.dumps(data, ensure_ascii=False, indent=indent)


def _sum_by_tax(comprobante: Comprobante, tipo: str, clave: str) -> Decimal:
    total = Decimal("0")
    bloques: list[Impuestos] = []
    if comprobante.impuestos is not None:
        bloques.append(comprobante.impuestos)
    else:
        # Sin nodo de impuestos global: se suman los impuestos de cada concepto.
        bloques.extend(c.impuestos for c in comprobante.conceptos if c.impuestos is not None)
    for bloque in bloques:
        items = bloque.traslados if tipo == "traslado" else bloque.retenciones
        for item in items:
            if item.impuesto == clave and item.importe is not None:
                total += item.importe
    return total


def iva_trasladado(c: Comprobante) -> Decimal:
    return _sum_by_tax(c, "traslado", "002")


def isr_retenido(c: Comprobante) -> Decimal:
    return _sum_by_tax(c, "retencion", "001")


def iva_retenido(c: Comprobante) -> Decimal:
    return _sum_by_tax(c, "retencion", "002")


def _amount(value: Decimal | None) -> str:
    return "" if value is None else str(value)


def comprobante_row(c: Comprobante) -> dict[str, str]:
    return {
        "archivo": Path(c.source).name if c.source else "",
        "uuid": c.uuid or "",
        "version": c.version,
        "serie": c.serie or "",
        "folio": c.folio or "",
        "fecha": c.fecha or "",
        "fecha_timbrado": (c.timbre.fecha_timbrado or "") if c.timbre else "",
        "tipo_de_comprobante": c.tipo_de_comprobante,
        "moneda": c.moneda or "",
        "tipo_cambio": _amount(c.tipo_cambio),
        "emisor_rfc": c.emisor.rfc,
        "emisor_nombre": c.emisor.nombre or "",
        "receptor_rfc": c.receptor.rfc,
        "receptor_nombre": c.receptor.nombre or "",
        "uso_cfdi": c.receptor.uso_cfdi or "",
        "subtotal": str(c.subtotal),
        "descuento": _amount(c.descuento),
        "iva_trasladado": str(iva_trasladado(c)),
        "total_trasladados": str(c.total_trasladados),
        "isr_retenido": str(isr_retenido(c)),
        "iva_retenido": str(iva_retenido(c)),
        "total_retenidos": str(c.total_retenidos),
        "total": str(c.total),
        "metodo_pago": c.metodo_pago or "",
        "forma_pago": c.forma_pago or "",
    }


def export_csv(comprobantes: Iterable[Comprobante], output: str | Path) -> Path:
    """Escribe un CSV con una fila por comprobante (UTF-8 con BOM para Excel)."""
    path = Path(output)
    if path.parent and not path.parent.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8-sig") as fh:
        writer = csv.DictWriter(fh, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        for c in comprobantes:
            writer.writerow(comprobante_row(c))
    return path


def _bucket() -> dict[str, Any]:
    return {"conteo": 0, "subtotal": Decimal("0"), "total": Decimal("0")}


def summarize_batch(comprobantes: Iterable[Comprobante]) -> dict[str, Any]:
    """Agrega un lote: conteo, totales por tipo y moneda, IVA trasladado y retenciones.

    Los montos se agrupan por moneda para no sumar importes en divisas distintas.
    """
    items = list(comprobantes)
    por_tipo: dict[str, dict[str, Any]] = {}
    por_moneda: dict[str, dict[str, Any]] = {}

    for c in items:
        tipo = c.tipo_de_comprobante or "?"
        moneda = c.moneda or "?"
        t = por_tipo.setdefault(tipo, {"conteo": 0, "por_moneda": {}})
        t["conteo"] += 1
        tm = t["por_moneda"].setdefault(moneda, {"subtotal": Decimal("0"), "total": Decimal("0")})
        tm["subtotal"] += c.subtotal
        tm["total"] += c.total

        m = por_moneda.setdefault(moneda, _bucket())
        m["conteo"] += 1
        m["subtotal"] += c.subtotal
        m["descuento"] = m.get("descuento", Decimal("0")) + (c.descuento or Decimal("0"))
        m["total"] += c.total
        m["iva_trasladado"] = m.get("iva_trasladado", Decimal("0")) + iva_trasladado(c)
        m["isr_retenido"] = m.get("isr_retenido", Decimal("0")) + isr_retenido(c)
        m["iva_retenido"] = m.get("iva_retenido", Decimal("0")) + iva_retenido(c)

    sin_timbre = sum(1 for c in items if c.timbre is None)
    return {
        "conteo": len(items),
        "sin_timbre": sin_timbre,
        "por_tipo": dict(sorted(por_tipo.items())),
        "por_moneda": dict(sorted(por_moneda.items())),
    }


def summary_to_json(summary: dict[str, Any], indent: int | None = 2) -> str:
    return json.dumps(_plain(summary), ensure_ascii=False, indent=indent)
