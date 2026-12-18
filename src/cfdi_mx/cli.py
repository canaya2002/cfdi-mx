"""Interfaz de línea de comandos de cfdi-mx."""

from __future__ import annotations

import argparse
import json
import sys
from decimal import Decimal
from pathlib import Path
from typing import Sequence

from . import __version__
from .exporter import export_csv, summarize_batch, summary_to_json, to_json
from .models import Comprobante
from .parser import CFDIParseError, find_xml_files, parse_cfdi
from .validator import validate_cfdi

TIPO_NOMBRES = {
    "I": "Ingreso",
    "E": "Egreso",
    "T": "Traslado",
    "N": "Nómina",
    "P": "Pago",
}


def _money(value: Decimal) -> str:
    return f"{value:,.2f}"


def _load(path: str) -> tuple[list[Comprobante], list[str]]:
    """Carga un archivo o todos los XML de un directorio; devuelve (comprobantes, errores)."""
    target = Path(path)
    if not target.exists():
        raise FileNotFoundError(f"No existe la ruta: {path}")
    files = find_xml_files(target)
    if target.is_dir() and not files:
        raise FileNotFoundError(f"No se encontraron archivos .xml en: {path}")
    comprobantes: list[Comprobante] = []
    errors: list[str] = []
    for file in files:
        try:
            comprobantes.append(parse_cfdi(file))
        except CFDIParseError as exc:
            errors.append(str(exc))
    return comprobantes, errors


def _print_errors(errors: list[str]) -> None:
    for err in errors:
        print(f"ERROR  {err}", file=sys.stderr)


def cmd_parse(args: argparse.Namespace) -> int:
    comprobantes, errors = _load(args.ruta)
    _print_errors(errors)
    if args.json:
        print(to_json(comprobantes))
    else:
        for c in comprobantes:
            nombre = Path(c.source).name if c.source else ""
            print(f"{nombre}")
            print(f"  Versión:    {c.version}   Tipo: {c.tipo_de_comprobante}   UUID: {c.uuid or '(sin timbre)'}")
            print(f"  Emisor:     {c.emisor.rfc}  {c.emisor.nombre or ''}")
            print(f"  Receptor:   {c.receptor.rfc}  {c.receptor.nombre or ''}")
            print(f"  Fecha:      {c.fecha or ''}   Moneda: {c.moneda or ''}")
            print(f"  Conceptos:  {len(c.conceptos)}")
            print(
                f"  SubTotal:   {_money(c.subtotal)}   Descuento: {_money(c.descuento or Decimal('0'))}"
                f"   Traslados: {_money(c.total_trasladados)}   Retenidos: {_money(c.total_retenidos)}"
            )
            print(f"  Total:      {_money(c.total)}")
    return 1 if errors else 0


def cmd_validate(args: argparse.Namespace) -> int:
    comprobantes, errors = _load(args.ruta)
    _print_errors(errors)
    invalidos = 0
    reportes = []
    for c in comprobantes:
        result = validate_cfdi(c)
        nombre = Path(c.source).name if c.source else ""
        if not result.is_valid:
            invalidos += 1
        if args.json:
            reportes.append(
                {
                    "archivo": nombre,
                    "uuid": result.uuid,
                    "valido": result.is_valid,
                    "issues": [
                        {"code": i.code, "severity": i.severity, "message": i.message, "field": i.field}
                        for i in result.issues
                    ],
                }
            )
            continue
        estado = "OK     " if result.is_valid else "INVALIDO"
        if result.is_valid and result.warnings:
            estado = "OK*    "
        print(f"{estado} {nombre}  {c.uuid or ''}".rstrip())
        for issue in result.issues:
            etiqueta = "error " if issue.severity == "error" else "aviso "
            print(f"         [{etiqueta}] {issue.code}: {issue.message}")
    if args.json:
        print(json.dumps(reportes, ensure_ascii=False, indent=2))
    else:
        print(
            f"\nRevisados: {len(comprobantes)}  Válidos: {len(comprobantes) - invalidos}  "
            f"Inválidos: {invalidos}  Con error de lectura: {len(errors)}"
        )
    return 1 if (invalidos or errors) else 0


def cmd_summary(args: argparse.Namespace) -> int:
    comprobantes, errors = _load(args.ruta)
    _print_errors(errors)
    summary = summarize_batch(comprobantes)
    if args.json:
        print(summary_to_json(summary))
        return 1 if errors else 0

    print(f"Comprobantes leídos: {summary['conteo']}")
    if summary["sin_timbre"]:
        print(f"Sin timbre fiscal:   {summary['sin_timbre']}")
    if errors:
        print(f"Con error de lectura: {len(errors)}")

    print("\nPor tipo de comprobante:")
    for tipo, datos in summary["por_tipo"].items():
        nombre = TIPO_NOMBRES.get(tipo, "Desconocido")
        for moneda, montos in sorted(datos["por_moneda"].items()):
            print(
                f"  {tipo} ({nombre}): {datos['conteo']}  {moneda}  "
                f"SubTotal {_money(montos['subtotal'])}  Total {_money(montos['total'])}"
            )

    print("\nPor moneda:")
    for moneda, m in summary["por_moneda"].items():
        print(f"  {moneda} ({m['conteo']} comprobantes)")
        print(f"    SubTotal:        {_money(m['subtotal'])}")
        print(f"    Descuento:       {_money(m['descuento'])}")
        print(f"    IVA trasladado:  {_money(m['iva_trasladado'])}")
        print(f"    ISR retenido:    {_money(m['isr_retenido'])}")
        print(f"    IVA retenido:    {_money(m['iva_retenido'])}")
        print(f"    Total:           {_money(m['total'])}")
    return 1 if errors else 0


def cmd_export(args: argparse.Namespace) -> int:
    comprobantes, errors = _load(args.ruta)
    _print_errors(errors)
    output = Path(args.output)
    if args.format == "csv":
        export_csv(comprobantes, output)
    else:
        if output.parent and not output.parent.exists():
            output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(to_json(comprobantes) + "\n", encoding="utf-8")
    print(f"Exportados {len(comprobantes)} comprobante(s) a {output} ({args.format}).")
    return 1 if errors else 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="cfdi-mx",
        description="Lee, valida, resume y exporta CFDI 4.0/3.3 (XML) sin dependencias externas.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="comando", required=True)

    p_parse = sub.add_parser("parse", help="Muestra los datos principales de uno o varios CFDI.")
    p_parse.add_argument("ruta", help="Archivo XML o directorio con XML.")
    p_parse.add_argument("--json", action="store_true", help="Salida en JSON.")
    p_parse.set_defaults(func=cmd_parse)

    p_val = sub.add_parser("validate", help="Valida estructura, RFC, UUID y consistencia de importes.")
    p_val.add_argument("ruta", help="Archivo XML o directorio con XML.")
    p_val.add_argument("--json", action="store_true", help="Salida en JSON.")
    p_val.set_defaults(func=cmd_validate)

    p_sum = sub.add_parser("summary", help="Resumen agregado de un lote de CFDI.")
    p_sum.add_argument("ruta", help="Archivo XML o directorio con XML.")
    p_sum.add_argument("--json", action="store_true", help="Salida en JSON.")
    p_sum.set_defaults(func=cmd_summary)

    p_exp = sub.add_parser("export", help="Exporta uno o varios CFDI a CSV o JSON.")
    p_exp.add_argument("ruta", help="Archivo XML o directorio con XML.")
    p_exp.add_argument("--format", "-f", choices=["csv", "json"], required=True, help="Formato de salida.")
    p_exp.add_argument("--output", "-o", required=True, help="Archivo de salida.")
    p_exp.set_defaults(func=cmd_export)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except FileNotFoundError as exc:
        print(f"ERROR  {exc}", file=sys.stderr)
        return 2
    except CFDIParseError as exc:
        print(f"ERROR  {exc}", file=sys.stderr)
        return 1
    except BrokenPipeError:
        return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
