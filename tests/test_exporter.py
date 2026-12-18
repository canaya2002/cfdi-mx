import csv
import json
from decimal import Decimal
from pathlib import Path

from cfdi_mx import export_csv, parse_cfdi, parse_directory, summarize_batch, to_dict, to_json
from cfdi_mx.exporter import CSV_COLUMNS, isr_retenido, iva_retenido, iva_trasladado


def test_to_dict_montos_como_texto(fixtures: Path):
    data = to_dict(parse_cfdi(fixtures / "ingreso_iva.xml"))
    assert data["total"] == "1160.00"
    assert data["emisor"]["rfc"] == "EKU9003173C9"
    assert data["timbre"]["uuid"] == "5F3A2B1C-9D8E-4F70-A1B2-C3D4E5F60718"
    assert data["conceptos"][0]["impuestos"]["traslados"][0]["importe"] == "160.00"


def test_to_json_uno_y_varios(fixtures: Path):
    c = parse_cfdi(fixtures / "ingreso_descuento_retenciones.xml")
    uno = json.loads(to_json(c))
    assert uno["descuento"] == "500.00"
    varios = json.loads(to_json([c, c]))
    assert isinstance(varios, list) and len(varios) == 2
    assert "PRESTADOR" in to_json(c)


def test_impuestos_por_clave(fixtures: Path):
    c = parse_cfdi(fixtures / "ingreso_descuento_retenciones.xml")
    assert iva_trasladado(c) == Decimal("1520.00")
    assert isr_retenido(c) == Decimal("950.00")
    assert iva_retenido(c) == Decimal("1013.33")


def test_impuestos_desde_conceptos_si_no_hay_nodo_global(fixtures: Path):
    c = parse_cfdi(fixtures / "ingreso_iva.xml")
    c.impuestos = None
    assert iva_trasladado(c) == Decimal("160.00")


def test_export_csv(tmp_path: Path, fixtures: Path):
    comprobantes, _ = parse_directory(fixtures)
    salida = export_csv(comprobantes, tmp_path / "salida" / "cfdi.csv")
    assert salida.exists()
    with salida.open(encoding="utf-8-sig", newline="") as fh:
        filas = list(csv.DictReader(fh))
    assert salida.read_bytes().startswith(b"\xef\xbb\xbf")
    assert list(filas[0].keys()) == CSV_COLUMNS
    assert len(filas) == 5
    por_archivo = {f["archivo"]: f for f in filas}
    fila = por_archivo["ingreso_descuento_retenciones.xml"]
    assert fila["isr_retenido"] == "950.00"
    assert fila["iva_retenido"] == "1013.33"
    assert fila["total"] == "9056.67"
    assert por_archivo["sin_timbre.xml"]["uuid"] == ""


def test_summarize_batch(fixtures: Path):
    comprobantes, _ = parse_directory(fixtures)
    s = summarize_batch(comprobantes)
    assert s["conteo"] == 5
    assert s["sin_timbre"] == 1
    assert s["por_tipo"]["I"]["conteo"] == 5
    mxn = s["por_moneda"]["MXN"]
    assert mxn["conteo"] == 5
    # 1000 + 10000 + 1500 + 250 + 300
    assert mxn["subtotal"] == Decimal("13050.00")
    # 160 + 1520 + 160 + 40 + 48
    assert mxn["iva_trasladado"] == Decimal("1928.00")
    assert mxn["isr_retenido"] == Decimal("950.00")
    assert mxn["iva_retenido"] == Decimal("1013.33")
    assert mxn["descuento"] == Decimal("500.00")


def test_summarize_batch_vacio():
    s = summarize_batch([])
    assert s["conteo"] == 0 and s["por_moneda"] == {}
