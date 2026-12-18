"""Modelos de datos para comprobantes CFDI."""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal

Severity = str  # "error" | "warning"


@dataclass(frozen=True)
class Impuesto:
    """Un traslado o una retención de impuestos."""

    tipo: str  # "traslado" | "retencion"
    impuesto: str  # 001 = ISR, 002 = IVA, 003 = IEPS
    base: Decimal | None = None
    tipo_factor: str | None = None
    tasa_o_cuota: Decimal | None = None
    importe: Decimal | None = None


@dataclass
class Impuestos:
    """Bloque de impuestos (de un concepto o del comprobante completo)."""

    traslados: list[Impuesto] = field(default_factory=list)
    retenciones: list[Impuesto] = field(default_factory=list)
    total_trasladados: Decimal | None = None
    total_retenidos: Decimal | None = None


@dataclass
class Concepto:
    clave_prod_serv: str
    cantidad: Decimal
    clave_unidad: str
    descripcion: str
    valor_unitario: Decimal
    importe: Decimal
    descuento: Decimal | None = None
    unidad: str | None = None
    no_identificacion: str | None = None
    objeto_imp: str | None = None
    impuestos: Impuestos | None = None


@dataclass
class Emisor:
    rfc: str
    nombre: str | None = None
    regimen_fiscal: str | None = None


@dataclass
class Receptor:
    rfc: str
    nombre: str | None = None
    uso_cfdi: str | None = None
    domicilio_fiscal: str | None = None
    regimen_fiscal: str | None = None


@dataclass
class TimbreFiscalDigital:
    uuid: str
    version: str | None = None
    fecha_timbrado: str | None = None
    rfc_prov_certif: str | None = None
    no_certificado_sat: str | None = None


@dataclass
class Comprobante:
    version: str
    tipo_de_comprobante: str
    subtotal: Decimal
    total: Decimal
    emisor: Emisor
    receptor: Receptor
    serie: str | None = None
    folio: str | None = None
    fecha: str | None = None
    moneda: str | None = None
    tipo_cambio: Decimal | None = None
    descuento: Decimal | None = None
    forma_pago: str | None = None
    metodo_pago: str | None = None
    lugar_expedicion: str | None = None
    conceptos: list[Concepto] = field(default_factory=list)
    impuestos: Impuestos | None = None
    timbre: TimbreFiscalDigital | None = None
    source: str | None = None

    @property
    def uuid(self) -> str | None:
        return self.timbre.uuid if self.timbre else None

    @property
    def total_trasladados(self) -> Decimal:
        if self.impuestos and self.impuestos.total_trasladados is not None:
            return self.impuestos.total_trasladados
        return Decimal("0")

    @property
    def total_retenidos(self) -> Decimal:
        if self.impuestos and self.impuestos.total_retenidos is not None:
            return self.impuestos.total_retenidos
        return Decimal("0")


@dataclass(frozen=True)
class ValidationIssue:
    code: str
    message: str
    severity: Severity = "error"
    field: str | None = None


@dataclass
class ValidationResult:
    issues: list[ValidationIssue] = field(default_factory=list)
    source: str | None = None
    uuid: str | None = None

    @property
    def errors(self) -> list[ValidationIssue]:
        return [i for i in self.issues if i.severity == "error"]

    @property
    def warnings(self) -> list[ValidationIssue]:
        return [i for i in self.issues if i.severity == "warning"]

    @property
    def is_valid(self) -> bool:
        return not self.errors
