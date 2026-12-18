from decimal import Decimal
from pathlib import Path

import pytest

from cfdi_mx import CFDIParseError, parse_cfdi, parse_directory
from cfdi_mx.parser import find_xml_files


def test_parse_ingreso_iva(fixtures: Path):
    c = parse_cfdi(fixtures / "ingreso_iva.xml")
    assert c.version == "4.0"
    assert c.tipo_de_comprobante == "I"
    assert c.serie == "A" and c.folio == "1001"
    assert c.emisor.rfc == "EKU9003173C9"
    assert c.emisor.regimen_fiscal == "601"
    assert c.receptor.rfc == "XAXX010101000"
    assert c.receptor.uso_cfdi == "S01"
    assert c.receptor.domicilio_fiscal == "06300"
    assert c.subtotal == Decimal("1000.00")
    assert c.total == Decimal("1160.00")
    assert isinstance(c.total, Decimal)
    assert len(c.conceptos) == 1
    concepto = c.conceptos[0]
    assert concepto.cantidad == Decimal("2")
    assert concepto.importe == Decimal("1000.00")
    assert concepto.objeto_imp == "02"
    assert concepto.impuestos is not None
    assert concepto.impuestos.traslados[0].tasa_o_cuota == Decimal("0.160000")
    assert c.impuestos is not None
    assert c.total_trasladados == Decimal("160.00")
    assert c.total_retenidos == Decimal("0")
    assert c.timbre is not None
    assert c.uuid == "5F3A2B1C-9D8E-4F70-A1B2-C3D4E5F60718"
    assert c.timbre.fecha_timbrado == "2026-03-02T10:16:05"
    assert c.source.endswith("ingreso_iva.xml")


def test_parse_acepta_ruta_str_bytes_y_contenido(fixtures: Path):
    path = fixtures / "ingreso_iva.xml"
    desde_path = parse_cfdi(path)
    desde_str = parse_cfdi(str(path))
    desde_bytes = parse_cfdi(path.read_bytes())
    desde_texto = parse_cfdi(path.read_text(encoding="utf-8"))
    for otro in (desde_str, desde_bytes, desde_texto):
        assert otro.uuid == desde_path.uuid
        assert otro.total == desde_path.total
    assert desde_bytes.source is None


def test_parse_con_bom(fixtures: Path):
    data = b"\xef\xbb\xbf" + (fixtures / "ingreso_iva.xml").read_bytes()
    assert parse_cfdi(data).total == Decimal("1160.00")


def test_parse_descuento_y_retenciones(fixtures: Path):
    c = parse_cfdi(fixtures / "ingreso_descuento_retenciones.xml")
    assert c.descuento == Decimal("500.00")
    assert c.conceptos[0].descuento == Decimal("500.00")
    assert c.total_retenidos == Decimal("1963.33")
    retenciones = c.impuestos.retenciones
    assert {r.impuesto for r in retenciones} == {"001", "002"}
    assert c.total == Decimal("9056.67")


def test_parse_cfdi_33(fixtures: Path):
    c = parse_cfdi(fixtures / "ingreso_33.xml")
    assert c.version == "3.3"
    assert c.receptor.domicilio_fiscal is None
    assert c.conceptos[0].objeto_imp is None
    assert c.uuid == "0F1E2D3C-4B5A-4968-8776-655443322110"


def test_parse_sin_timbre(fixtures: Path):
    c = parse_cfdi(fixtures / "sin_timbre.xml")
    assert c.timbre is None
    assert c.uuid is None


def test_parse_malformado(fixtures: Path):
    with pytest.raises(CFDIParseError, match="XML malformado"):
        parse_cfdi(fixtures / "malformado.xml")


def test_parse_no_es_cfdi():
    with pytest.raises(CFDIParseError, match="Comprobante"):
        parse_cfdi("<root><a/></root>")


def test_parse_monto_invalido(fixtures: Path):
    xml = (fixtures / "ingreso_iva.xml").read_text(encoding="utf-8").replace('Total="1160.00"', 'Total="abc"')
    with pytest.raises(CFDIParseError, match="Total"):
        parse_cfdi(xml)


def test_parse_falta_emisor(fixtures: Path):
    xml = (fixtures / "sin_timbre.xml").read_text(encoding="utf-8")
    inicio = xml.index("<cfdi:Emisor")
    fin = xml.index("/>", inicio) + 2
    with pytest.raises(CFDIParseError, match="Emisor"):
        parse_cfdi(xml[:inicio] + xml[fin:])


def test_parse_archivo_inexistente(tmp_path: Path):
    with pytest.raises(FileNotFoundError):
        parse_cfdi(tmp_path / "no_existe.xml")


def test_parse_directory(fixtures: Path):
    comprobantes, errores = parse_directory(fixtures)
    assert len(comprobantes) == 5
    assert len(errores) == 1
    assert "malformado.xml" in str(errores[0])


def test_parse_directory_archivo_unico(fixtures: Path):
    comprobantes, errores = parse_directory(fixtures / "ingreso_iva.xml")
    assert len(comprobantes) == 1 and not errores


def test_find_xml_recursivo(tmp_path: Path, fixtures: Path):
    sub = tmp_path / "2026" / "03"
    sub.mkdir(parents=True)
    (sub / "factura.XML").write_bytes((fixtures / "ingreso_iva.xml").read_bytes())
    (tmp_path / "nota.txt").write_text("no es xml")
    assert len(find_xml_files(tmp_path)) == 1
    assert find_xml_files(tmp_path, recursive=False) == []
    with pytest.raises(FileNotFoundError):
        find_xml_files(tmp_path / "nada")



def test_parse_utf16(fixtures: Path):
    texto = (fixtures / "ingreso_iva.xml").read_text(encoding="utf-8")
    for codificacion in ("utf-16", "utf-16-le", "utf-16-be"):
        assert parse_cfdi(texto.encode(codificacion)).total == Decimal("1160.00")


def test_parse_concepto_sin_cantidad(fixtures: Path):
    xml = (fixtures / "ingreso_iva.xml").read_text(encoding="utf-8").replace('Cantidad="2" ', "")
    with pytest.raises(CFDIParseError, match="Cantidad"):
        parse_cfdi(xml)
