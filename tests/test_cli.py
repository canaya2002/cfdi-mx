import csv
import json
from pathlib import Path

import pytest

from cfdi_mx.cli import main


def run(capsys, *args):
    code = main(list(args))
    out = capsys.readouterr()
    return code, out.out, out.err


def test_parse_texto(capsys, fixtures: Path):
    code, out, _ = run(capsys, "parse", str(fixtures / "ingreso_iva.xml"))
    assert code == 0
    assert "EKU9003173C9" in out
    assert "1,160.00" in out


def test_parse_json_directorio(capsys, fixtures: Path):
    code, out, err = run(capsys, "parse", str(fixtures), "--json")
    assert code == 1  # el XML malformado se reporta
    assert "malformado.xml" in err
    data = json.loads(out)
    assert len(data) == 5


def test_validate_valido(capsys, fixtures: Path):
    code, out, _ = run(capsys, "validate", str(fixtures / "ingreso_iva.xml"))
    assert code == 0
    assert "OK" in out and "Inválidos: 0" in out


def test_validate_invalido(capsys, fixtures: Path):
    code, out, _ = run(capsys, "validate", str(fixtures / "errores_totales_rfc.xml"), "--json")
    assert code == 1
    data = json.loads(out)
    assert data[0]["valido"] is False
    assert "RFC_INVALIDO" in {i["code"] for i in data[0]["issues"]}


def test_validate_directorio(capsys, fixtures: Path):
    code, out, err = run(capsys, "validate", str(fixtures))
    assert code == 1
    assert "Revisados: 5" in out
    assert "Inválidos: 1" in out
    assert "SIN_TIMBRE" in out


def test_summary(capsys, fixtures: Path):
    code, out, _ = run(capsys, "summary", str(fixtures))
    assert code == 1  # malformado.xml
    assert "Comprobantes leídos: 5" in out
    assert "1,928.00" in out


def test_summary_json(capsys, fixtures: Path):
    code, out, _ = run(capsys, "summary", str(fixtures / "ingreso_iva.xml"), "--json")
    assert code == 0
    assert json.loads(out)["por_moneda"]["MXN"]["iva_trasladado"] == "160.00"


def test_export_csv(capsys, tmp_path: Path, fixtures: Path):
    salida = tmp_path / "cfdi.csv"
    code, out, _ = run(capsys, "export", str(fixtures), "--format", "csv", "-o", str(salida))
    assert code == 1
    with salida.open(encoding="utf-8-sig", newline="") as fh:
        assert len(list(csv.DictReader(fh))) == 5
    assert "Exportados 5" in out


def test_export_json(capsys, tmp_path: Path, fixtures: Path):
    salida = tmp_path / "cfdi.json"
    code, _, _ = run(capsys, "export", str(fixtures / "ingreso_iva.xml"), "-f", "json", "-o", str(salida))
    assert code == 0
    assert json.loads(salida.read_text(encoding="utf-8"))[0]["total"] == "1160.00"


def test_ruta_inexistente(capsys, tmp_path: Path):
    code, _, err = run(capsys, "parse", str(tmp_path / "nada"))
    assert code == 2
    assert "No existe" in err


def test_directorio_sin_xml(capsys, tmp_path: Path):
    code, _, err = run(capsys, "summary", str(tmp_path))
    assert code == 2
    assert "No se encontraron" in err


def test_sin_comando():
    with pytest.raises(SystemExit) as exc:
        main([])
    assert exc.value.code == 2


def test_version(capsys):
    with pytest.raises(SystemExit) as exc:
        main(["--version"])
    assert exc.value.code == 0
    assert "cfdi-mx" in capsys.readouterr().out
