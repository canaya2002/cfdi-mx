from decimal import Decimal
from pathlib import Path

import pytest

from cfdi_mx import parse_cfdi, validate_cfdi
from cfdi_mx.validator import is_uuid_format, is_valid_rfc


def codes(result, severity=None):
    return {i.code for i in result.issues if severity is None or i.severity == severity}


@pytest.mark.parametrize(
    "rfc",
    ["EKU9003173C9", "XAXX010101000", "XEXX010101000", "ABC010101AB1", "ABCD010101AB1", "Ñ&A010101AA1"],
)
def test_rfc_validos(rfc):
    assert is_valid_rfc(rfc)


@pytest.mark.parametrize(
    "rfc", ["", "EKU9003173", "ABC123", "EKU9003173C9X", "123456789012", "EKU-003173C9", "ABC991301AB1", "ABCD900230AB1"]
)
def test_rfc_invalidos(rfc):
    assert not is_valid_rfc(rfc)


def test_uuid_formato():
    assert is_uuid_format("5f3a2b1c-9d8e-4f70-a1b2-c3d4e5f60718")
    assert not is_uuid_format("1234-NO-ES-UUID")
    assert not is_uuid_format("5F3A2B1C9D8E4F70A1B2C3D4E5F60718")


def test_uuid_no_v4(fixtures: Path):
    from cfdi_mx.validator import is_uuid_v4

    assert is_uuid_v4("5F3A2B1C-9D8E-4F70-A1B2-C3D4E5F60718")
    assert not is_uuid_v4("5F3A2B1C-9D8E-1F70-A1B2-C3D4E5F60718")
    c = parse_cfdi(fixtures / "ingreso_iva.xml")
    c.timbre.uuid = "5F3A2B1C-9D8E-1F70-A1B2-C3D4E5F60718"
    assert "UUID_NO_V4" in codes(validate_cfdi(c), "error")


@pytest.mark.parametrize("nombre", ["ingreso_iva.xml", "ingreso_descuento_retenciones.xml", "ingreso_33.xml"])
def test_comprobantes_validos(fixtures: Path, nombre: str):
    result = validate_cfdi(parse_cfdi(fixtures / nombre))
    assert result.is_valid, result.issues
    assert result.issues == []


def test_comprobante_con_errores(fixtures: Path):
    result = validate_cfdi(parse_cfdi(fixtures / "errores_totales_rfc.xml"))
    assert not result.is_valid
    assert {"RFC_INVALIDO", "UUID_INVALIDO", "SUBTOTAL_INCONSISTENTE", "TOTAL_INCONSISTENTE"} <= codes(
        result, "error"
    )
    assert result.source.endswith("errores_totales_rfc.xml")


def test_sin_timbre_es_advertencia(fixtures: Path):
    result = validate_cfdi(parse_cfdi(fixtures / "sin_timbre.xml"))
    assert result.is_valid
    assert codes(result, "warning") == {"SIN_TIMBRE"}
    assert result.warnings[0].severity == "warning"


def test_version_y_tipo_invalidos(fixtures: Path):
    c = parse_cfdi(fixtures / "ingreso_iva.xml")
    c.version = "3.2"
    c.tipo_de_comprobante = "X"
    result = validate_cfdi(c)
    assert {"VERSION_NO_SOPORTADA", "TIPO_COMPROBANTE_INVALIDO"} <= codes(result, "error")


def test_tolerancia_de_redondeo(fixtures: Path):
    c = parse_cfdi(fixtures / "ingreso_iva.xml")
    c.total = Decimal("1160.01")
    assert validate_cfdi(c).is_valid
    c.total = Decimal("1160.02")
    assert "TOTAL_INCONSISTENTE" in codes(validate_cfdi(c), "error")


def test_totales_impuestos_inconsistentes(fixtures: Path):
    c = parse_cfdi(fixtures / "ingreso_descuento_retenciones.xml")
    c.impuestos.total_retenidos = Decimal("1900.00")
    errores = codes(validate_cfdi(c), "error")
    assert "RETENIDOS_INCONSISTENTES" in errores
    assert "TOTAL_INCONSISTENTE" in errores


def test_concepto_importe_inconsistente(fixtures: Path):
    c = parse_cfdi(fixtures / "ingreso_iva.xml")
    c.conceptos[0].valor_unitario = Decimal("400.00")
    assert "CONCEPTO_IMPORTE_INCONSISTENTE" in codes(validate_cfdi(c), "warning")


def test_tipo_pago_total_cero(fixtures: Path):
    c = parse_cfdi(fixtures / "ingreso_iva.xml")
    c.tipo_de_comprobante = "P"
    assert "TOTAL_NO_CERO" in codes(validate_cfdi(c), "warning")
    c.subtotal = Decimal("0")
    c.total = Decimal("0")
    c.conceptos = []
    c.impuestos = None
    assert validate_cfdi(c).is_valid


def test_rfc_faltante_y_uuid_faltante(fixtures: Path):
    c = parse_cfdi(fixtures / "ingreso_iva.xml")
    c.receptor.rfc = ""
    c.timbre.uuid = ""
    assert {"RFC_FALTANTE", "UUID_FALTANTE"} <= codes(validate_cfdi(c), "error")



def test_tolerancia_total_no_crece_con_conceptos(fixtures: Path):
    c = parse_cfdi(fixtures / "ingreso_iva.xml")
    c.conceptos = c.conceptos * 50
    c.subtotal = Decimal("50000.00")
    c.total = Decimal("50000.50")
    c.impuestos = None
    assert "TOTAL_INCONSISTENTE" in codes(validate_cfdi(c), "error")


def test_rfc_minusculas_advertencia(fixtures: Path):
    c = parse_cfdi(fixtures / "ingreso_iva.xml")
    c.emisor.rfc = "eku9003173c9"
    result = validate_cfdi(c)
    assert result.is_valid
    assert "RFC_MINUSCULAS" in codes(result, "warning")


def test_moneda_xxx_tipo_cambio(fixtures: Path):
    c = parse_cfdi(fixtures / "ingreso_iva.xml")
    c.moneda = "XXX"
    c.tipo_cambio = Decimal("2")
    assert "TIPO_CAMBIO_XXX" in codes(validate_cfdi(c), "warning")
