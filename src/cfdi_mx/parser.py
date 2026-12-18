"""Lectura de CFDI 4.0 y 3.3 a partir de XML (solo biblioteca estándar)."""

from __future__ import annotations

import os
import re
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Union
from xml.etree import ElementTree as ET

from .models import (
    Comprobante,
    Concepto,
    Emisor,
    Impuesto,
    Impuestos,
    Receptor,
    TimbreFiscalDigital,
)

XmlSource = Union[str, bytes, "os.PathLike[str]"]

NS_CFDI_40 = "http://www.sat.gob.mx/cfd/4"
NS_CFDI_33 = "http://www.sat.gob.mx/cfd/3"
NS_TFD = "http://www.sat.gob.mx/TimbreFiscalDigital"


class CFDIParseError(ValueError):
    """El archivo no es un XML CFDI legible."""

    def __init__(self, message: str, source: str | None = None) -> None:
        self.source = source
        super().__init__(f"{source}: {message}" if source else message)


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _namespace(tag: str) -> str | None:
    if tag.startswith("{"):
        return tag[1:].split("}", 1)[0]
    return None


def _children(element: ET.Element, name: str) -> list[ET.Element]:
    return [c for c in element if _local(c.tag) == name]


def _child(element: ET.Element, name: str) -> ET.Element | None:
    found = _children(element, name)
    return found[0] if found else None


def _decimal(value: str | None, attr: str, source: str | None) -> Decimal | None:
    if value is None:
        return None
    value = value.strip()
    if not value:
        return None
    try:
        result = Decimal(value)
    except InvalidOperation:
        raise CFDIParseError(f"valor numérico inválido en '{attr}': {value!r}", source) from None
    if not result.is_finite():
        raise CFDIParseError(f"valor numérico inválido en '{attr}': {value!r}", source)
    return result


def _required_decimal(element: ET.Element, attr: str, source: str | None) -> Decimal:
    value = _decimal(element.get(attr), attr, source)
    if value is None:
        raise CFDIParseError(f"falta el atributo obligatorio '{attr}'", source)
    return value


_ENCODING_DECL = re.compile(r"^(\s*<\?xml[^?]*?)\s+encoding\s*=\s*(['\"])[^'\"]*\2")


def _strip_encoding_declaration(text: str) -> str:
    """Elimina el atributo encoding de la declaración XML (el texto ya está decodificado)."""
    return _ENCODING_DECL.sub(r"\1", text, count=1)


def _load_root(xml_source: XmlSource) -> tuple[ET.Element, str | None]:
    source: str | None = None
    data: str | bytes
    if isinstance(xml_source, bytes):
        data = xml_source
    elif isinstance(xml_source, os.PathLike):
        source = str(xml_source)
        data = Path(xml_source).read_bytes()
    else:
        text = xml_source
        stripped = text.lstrip("\ufeff \t\r\n")
        if stripped.startswith("<") or "\x00" in text[:64]:
            data = text
        else:
            source = text
            data = Path(text).read_bytes()

    if isinstance(data, str):
        data = data.lstrip("\ufeff")
        if data.lstrip().startswith("<") and "\x00" in data[:64]:
            raise CFDIParseError("codificación no soportada (posible UTF-16 sin BOM)", source)
    elif data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        # UTF-16 con BOM: se decodifica y se ajusta la declaración de codificación.
        try:
            data = data.decode("utf-16")
        except UnicodeDecodeError as exc:
            raise CFDIParseError(f"codificación UTF-16 inválida: {exc}", source) from None
        data = _strip_encoding_declaration(data)
    else:
        data = data.removeprefix(b"\xef\xbb\xbf")
        if b"\x00" in data[:64]:
            # UTF-16 sin BOM: '<' seguido de byte nulo (LE) o byte nulo seguido de '<' (BE).
            if data[:2] == b"<\x00":
                data = data.decode("utf-16-le")
            elif data[:2] == b"\x00<":
                data = data.decode("utf-16-be")
            else:
                raise CFDIParseError("codificación no soportada", source)
            data = _strip_encoding_declaration(data)
        # Quitar espacios antes de la declaración XML (algunos sistemas los agregan).
        data = data.lstrip()

    try:
        root = ET.fromstring(data)
    except ET.ParseError as exc:
        raise CFDIParseError(f"XML malformado: {exc}", source) from None
    except LookupError as exc:
        raise CFDIParseError(f"codificación no soportada: {exc}", source) from None

    if _local(root.tag) != "Comprobante":
        raise CFDIParseError(
            f"el elemento raíz es '{_local(root.tag)}', se esperaba 'Comprobante'", source
        )
    return root, source


def _parse_impuesto(element: ET.Element, tipo: str, source: str | None) -> Impuesto:
    return Impuesto(
        tipo=tipo,
        impuesto=element.get("Impuesto", ""),
        base=_decimal(element.get("Base"), "Base", source),
        tipo_factor=element.get("TipoFactor"),
        tasa_o_cuota=_decimal(element.get("TasaOCuota"), "TasaOCuota", source),
        importe=_decimal(element.get("Importe"), "Importe", source),
    )


def _parse_impuestos(element: ET.Element | None, source: str | None) -> Impuestos | None:
    if element is None:
        return None
    impuestos = Impuestos(
        total_trasladados=_decimal(
            element.get("TotalImpuestosTrasladados"), "TotalImpuestosTrasladados", source
        ),
        total_retenidos=_decimal(
            element.get("TotalImpuestosRetenidos"), "TotalImpuestosRetenidos", source
        ),
    )
    traslados = _child(element, "Traslados")
    if traslados is not None:
        impuestos.traslados = [
            _parse_impuesto(t, "traslado", source) for t in _children(traslados, "Traslado")
        ]
    retenciones = _child(element, "Retenciones")
    if retenciones is not None:
        impuestos.retenciones = [
            _parse_impuesto(r, "retencion", source) for r in _children(retenciones, "Retencion")
        ]
    return impuestos


def _parse_concepto(element: ET.Element, source: str | None) -> Concepto:
    return Concepto(
        clave_prod_serv=element.get("ClaveProdServ", ""),
        cantidad=_required_decimal(element, "Cantidad", source),
        clave_unidad=element.get("ClaveUnidad", ""),
        descripcion=element.get("Descripcion", ""),
        valor_unitario=_required_decimal(element, "ValorUnitario", source),
        importe=_required_decimal(element, "Importe", source),
        descuento=_decimal(element.get("Descuento"), "Descuento", source),
        unidad=element.get("Unidad"),
        no_identificacion=element.get("NoIdentificacion"),
        objeto_imp=element.get("ObjetoImp"),
        impuestos=_parse_impuestos(_child(element, "Impuestos"), source),
    )


def _parse_timbre(root: ET.Element) -> TimbreFiscalDigital | None:
    for complemento in _children(root, "Complemento"):
        for node in complemento.iter():
            if _local(node.tag) == "TimbreFiscalDigital" and _namespace(node.tag) in (NS_TFD, None):
                return TimbreFiscalDigital(
                    uuid=(node.get("UUID") or "").strip(),
                    version=node.get("Version") or node.get("version"),
                    fecha_timbrado=node.get("FechaTimbrado"),
                    rfc_prov_certif=node.get("RfcProvCertif"),
                    no_certificado_sat=node.get("NoCertificadoSAT"),
                )
    return None


def parse_cfdi(xml_source: XmlSource) -> Comprobante:
    """Lee un CFDI desde una ruta, una cadena XML o bytes y devuelve un :class:`Comprobante`.

    Soporta CFDI 4.0 y lectura básica de CFDI 3.3. Lanza :class:`CFDIParseError`
    si el XML está malformado o no es un comprobante.
    """
    root, source = _load_root(xml_source)

    emisor_el = _child(root, "Emisor")
    receptor_el = _child(root, "Receptor")
    if emisor_el is None:
        raise CFDIParseError("falta el nodo 'Emisor'", source)
    if receptor_el is None:
        raise CFDIParseError("falta el nodo 'Receptor'", source)

    emisor = Emisor(
        rfc=(emisor_el.get("Rfc") or "").strip(),
        nombre=emisor_el.get("Nombre"),
        regimen_fiscal=emisor_el.get("RegimenFiscal"),
    )
    receptor = Receptor(
        rfc=(receptor_el.get("Rfc") or "").strip(),
        nombre=receptor_el.get("Nombre"),
        uso_cfdi=receptor_el.get("UsoCFDI"),
        domicilio_fiscal=receptor_el.get("DomicilioFiscalReceptor"),
        regimen_fiscal=receptor_el.get("RegimenFiscalReceptor"),
    )

    conceptos: list[Concepto] = []
    conceptos_el = _child(root, "Conceptos")
    if conceptos_el is not None:
        conceptos = [_parse_concepto(c, source) for c in _children(conceptos_el, "Concepto")]

    # Los impuestos del comprobante son hijos directos; los de concepto están anidados.
    impuestos = _parse_impuestos(_child(root, "Impuestos"), source)

    return Comprobante(
        version=(root.get("Version") or root.get("version") or "").strip(),
        tipo_de_comprobante=(root.get("TipoDeComprobante") or "").strip(),
        subtotal=_required_decimal(root, "SubTotal", source),
        total=_required_decimal(root, "Total", source),
        emisor=emisor,
        receptor=receptor,
        serie=root.get("Serie"),
        folio=root.get("Folio"),
        fecha=root.get("Fecha"),
        moneda=root.get("Moneda"),
        tipo_cambio=_decimal(root.get("TipoCambio"), "TipoCambio", source),
        descuento=_decimal(root.get("Descuento"), "Descuento", source),
        forma_pago=root.get("FormaPago"),
        metodo_pago=root.get("MetodoPago"),
        lugar_expedicion=root.get("LugarExpedicion"),
        conceptos=conceptos,
        impuestos=impuestos,
        timbre=_parse_timbre(root),
        source=source,
    )


def find_xml_files(path: str | os.PathLike[str], recursive: bool = True) -> list[Path]:
    """Lista los archivos `.xml` (sin distinguir mayúsculas) dentro de *path*."""
    base = Path(path)
    if not base.exists():
        raise FileNotFoundError(f"no existe la ruta: {base}")
    if base.is_file():
        return [base]
    iterator = base.rglob("*") if recursive else base.glob("*")
    return sorted(p for p in iterator if p.is_file() and p.suffix.lower() == ".xml")


def parse_directory(
    path: str | os.PathLike[str], recursive: bool = True
) -> tuple[list[Comprobante], list[CFDIParseError]]:
    """Lee todos los XML de un directorio.

    Devuelve `(comprobantes, errores)` para que un archivo dañado no detenga
    el procesamiento del lote completo.
    """
    comprobantes: list[Comprobante] = []
    errors: list[CFDIParseError] = []
    for xml_file in find_xml_files(path, recursive=recursive):
        try:
            comprobantes.append(parse_cfdi(xml_file))
        except CFDIParseError as exc:
            errors.append(exc)
    return comprobantes, errors
