"""Validaciones estructurales y aritméticas de CFDI 4.0 / 3.3."""

from __future__ import annotations

import datetime
import re
from decimal import Decimal

from .models import Comprobante, Impuestos, ValidationIssue, ValidationResult

VERSIONES_SOPORTADAS = {"3.3", "4.0"}
TIPOS_COMPROBANTE = {"I", "E", "T", "N", "P"}
TIPOS_SIN_IMPORTE = {"T", "P"}  # Traslado y Pago se emiten con Total = 0
RFC_GENERICOS = {"XAXX010101000", "XEXX010101000"}

# Persona moral: 3 caracteres + fecha AAMMDD + homoclave. Persona física: 4 + fecha + homoclave.
_RFC_MORAL = re.compile(r"^[A-ZÑ&]{3}\d{6}[A-Z0-9]{3}$")
_RFC_FISICA = re.compile(r"^[A-ZÑ&]{4}\d{6}[A-Z0-9]{3}$")
_UUID = re.compile(
    r"^[0-9A-F]{8}-[0-9A-F]{4}-[0-9A-F]{4}-[0-9A-F]{4}-[0-9A-F]{12}$", re.IGNORECASE
)
# Folio fiscal del SAT: UUID versión 4 (el tercer grupo inicia con 4 y el cuarto con 8, 9, A o B).
_UUID_V4 = re.compile(
    r"^[0-9A-F]{8}-[0-9A-F]{4}-4[0-9A-F]{3}-[89AB][0-9A-F]{3}-[0-9A-F]{12}$", re.IGNORECASE
)

# Tolerancia por redondeo para totales del comprobante (un centavo en MXN).
# Para SubTotal vs suma de conceptos, el redondeo puede acumularse: un centavo por concepto.
TOLERANCIA_BASE = Decimal("0.01")


def is_valid_rfc(rfc: str) -> bool:
    """Indica si *rfc* tiene formato de persona física, moral o es un RFC genérico."""
    rfc = (rfc or "").strip().upper()
    if rfc in RFC_GENERICOS:
        return True
    if not (_RFC_MORAL.match(rfc) or _RFC_FISICA.match(rfc)):
        return False
    # La parte AAMMDD debe ser una fecha válida.
    fecha = rfc[-9:-3]
    try:
        datetime.datetime.strptime(fecha, "%y%m%d")
    except ValueError:
        return False
    return True


def is_uuid_format(value: str) -> bool:
    """Indica si *value* tiene la forma 8-4-4-4-12 de un UUID."""
    return bool(_UUID.match((value or "").strip()))


def is_uuid_v4(value: str) -> bool:
    """Indica si *value* es un UUID versión 4."""
    return bool(_UUID_V4.match((value or "").strip()))


def _tolerance(comprobante: Comprobante) -> Decimal:
    return TOLERANCIA_BASE * max(1, len(comprobante.conceptos))


def _fmt(value: Decimal) -> str:
    return f"{value:.2f}"


def _sum_impuestos(impuestos: Impuestos | None, tipo: str, clave: str | None = None) -> Decimal:
    if impuestos is None:
        return Decimal("0")
    items = impuestos.traslados if tipo == "traslado" else impuestos.retenciones
    total = Decimal("0")
    for item in items:
        if clave is not None and item.impuesto != clave:
            continue
        if item.importe is not None:
            total += item.importe
    return total


def validate_cfdi(comprobante: Comprobante) -> ValidationResult:
    """Valida un comprobante y devuelve errores y advertencias.

    No sustituye la validación contra los XSD oficiales del SAT ni la verificación
    del sello digital; revisa versión, RFC, UUID, tipo y consistencia de importes.
    """
    result = ValidationResult(source=comprobante.source, uuid=comprobante.uuid)
    issues = result.issues

    def error(code: str, message: str, field: str | None = None) -> None:
        issues.append(ValidationIssue(code, message, "error", field))

    def warning(code: str, message: str, field: str | None = None) -> None:
        issues.append(ValidationIssue(code, message, "warning", field))

    # Versión
    if comprobante.version not in VERSIONES_SOPORTADAS:
        error(
            "VERSION_NO_SOPORTADA",
            f"Versión '{comprobante.version}' no soportada (se esperaba 4.0 o 3.3).",
            "Version",
        )

    # Tipo de comprobante
    tipo = comprobante.tipo_de_comprobante
    if tipo not in TIPOS_COMPROBANTE:
        error(
            "TIPO_COMPROBANTE_INVALIDO",
            f"TipoDeComprobante '{tipo}' inválido (valores válidos: I, E, T, N, P).",
            "TipoDeComprobante",
        )

    # RFC
    for field_name, rfc in (("Emisor.Rfc", comprobante.emisor.rfc), ("Receptor.Rfc", comprobante.receptor.rfc)):
        if not rfc:
            error("RFC_FALTANTE", f"Falta el RFC en {field_name}.", field_name)
        elif not is_valid_rfc(rfc):
            error(
                "RFC_INVALIDO",
                f"RFC '{rfc}' en {field_name} no tiene un formato válido "
                "(12 caracteres para persona moral, 13 para persona física).",
                field_name,
            )
        elif rfc != rfc.upper():
            warning("RFC_MINUSCULAS", f"El RFC '{rfc}' en {field_name} contiene minúsculas.", field_name)

    # Timbre fiscal
    if comprobante.timbre is None:
        warning(
            "SIN_TIMBRE",
            "El comprobante no tiene TimbreFiscalDigital (no está timbrado o es un borrador).",
            "Complemento",
        )
    else:
        uuid = comprobante.timbre.uuid
        if not uuid:
            error("UUID_FALTANTE", "El TimbreFiscalDigital no tiene UUID.", "TimbreFiscalDigital.UUID")
        elif not is_uuid_format(uuid):
            error(
                "UUID_INVALIDO",
                f"El UUID '{uuid}' no tiene el formato de 36 caracteres "
                "xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx.",
                "TimbreFiscalDigital.UUID",
            )
        elif not is_uuid_v4(uuid):
            error(
                "UUID_NO_V4",
                f"El UUID '{uuid}' tiene formato válido pero no es versión 4, "
                "como exige el folio fiscal del SAT.",
                "TimbreFiscalDigital.UUID",
            )

    # Conceptos
    if not comprobante.conceptos:
        if tipo not in TIPOS_SIN_IMPORTE:
            warning("SIN_CONCEPTOS", "El comprobante no tiene conceptos.", "Conceptos")
    else:
        for idx, concepto in enumerate(comprobante.conceptos, start=1):
            esperado = concepto.cantidad * concepto.valor_unitario
            if abs(concepto.importe - esperado) > TOLERANCIA_BASE:
                warning(
                    "CONCEPTO_IMPORTE_INCONSISTENTE",
                    f"Concepto {idx}: Importe {_fmt(concepto.importe)} difiere de "
                    f"Cantidad × ValorUnitario = {_fmt(esperado)}.",
                    f"Concepto[{idx}].Importe",
                )

    tolerancia = _tolerance(comprobante)

    # SubTotal vs suma de importes de conceptos
    if comprobante.conceptos:
        suma = sum((c.importe for c in comprobante.conceptos), Decimal("0"))
        if abs(comprobante.subtotal - suma) > tolerancia:
            error(
                "SUBTOTAL_INCONSISTENTE",
                f"SubTotal {_fmt(comprobante.subtotal)} no coincide con la suma de "
                f"importes de conceptos {_fmt(suma)}.",
                "SubTotal",
            )

        # Descuento vs suma de descuentos de conceptos (solo si algún concepto lo declara)
        if any(c.descuento is not None for c in comprobante.conceptos):
            suma_desc = sum((c.descuento or Decimal("0") for c in comprobante.conceptos), Decimal("0"))
            descuento = comprobante.descuento or Decimal("0")
            if abs(descuento - suma_desc) > TOLERANCIA_BASE:
                warning(
                    "DESCUENTO_INCONSISTENTE",
                    f"Descuento {_fmt(descuento)} no coincide con la suma de descuentos "
                    f"de conceptos {_fmt(suma_desc)}.",
                    "Descuento",
                )

    # Totales de impuestos vs suma de traslados/retenciones del comprobante
    imp = comprobante.impuestos
    if imp is not None:
        if imp.traslados and imp.total_trasladados is not None:
            suma = _sum_impuestos(imp, "traslado")
            if abs(imp.total_trasladados - suma) > TOLERANCIA_BASE:
                error(
                    "TRASLADADOS_INCONSISTENTES",
                    f"TotalImpuestosTrasladados {_fmt(imp.total_trasladados)} no coincide con "
                    f"la suma de traslados {_fmt(suma)}.",
                    "Impuestos.TotalImpuestosTrasladados",
                )
        if imp.retenciones and imp.total_retenidos is not None:
            suma = _sum_impuestos(imp, "retencion")
            if abs(imp.total_retenidos - suma) > TOLERANCIA_BASE:
                error(
                    "RETENIDOS_INCONSISTENTES",
                    f"TotalImpuestosRetenidos {_fmt(imp.total_retenidos)} no coincide con "
                    f"la suma de retenciones {_fmt(suma)}.",
                    "Impuestos.TotalImpuestosRetenidos",
                )

    # Total
    descuento = comprobante.descuento or Decimal("0")
    if descuento > comprobante.subtotal:
        error(
            "DESCUENTO_MAYOR_SUBTOTAL",
            f"Descuento {_fmt(descuento)} es mayor que SubTotal {_fmt(comprobante.subtotal)}.",
            "Descuento",
        )

    if tipo in TIPOS_SIN_IMPORTE:
        if comprobante.total != 0:
            warning(
                "TOTAL_NO_CERO",
                f"Los comprobantes tipo '{tipo}' normalmente tienen Total 0; "
                f"se encontró {_fmt(comprobante.total)}.",
                "Total",
            )
    else:
        esperado = (
            comprobante.subtotal
            - descuento
            + comprobante.total_trasladados
            - comprobante.total_retenidos
        )
        if abs(comprobante.total - esperado) > TOLERANCIA_BASE:
            error(
                "TOTAL_INCONSISTENTE",
                f"Total {_fmt(comprobante.total)} no coincide con SubTotal - Descuento + "
                f"Traslados - Retenidos = {_fmt(esperado)}.",
                "Total",
            )

    # Moneda
    if comprobante.moneda == "XXX":
        if comprobante.tipo_cambio is not None and comprobante.tipo_cambio != Decimal("1"):
            warning(
                "TIPO_CAMBIO_XXX",
                f"La moneda 'XXX' no debe declarar TipoCambio distinto de 1; "
                f"se encontró {comprobante.tipo_cambio}.",
                "TipoCambio",
            )
    elif comprobante.moneda and comprobante.moneda != "MXN":
        if comprobante.tipo_cambio is None:
            warning(
                "SIN_TIPO_CAMBIO",
                f"Moneda '{comprobante.moneda}' distinta de MXN sin TipoCambio.",
                "TipoCambio",
            )

    return result
