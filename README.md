# cfdi-mx

[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Licencia MIT](https://img.shields.io/badge/licencia-MIT-green.svg)](LICENSE)
[![CI](https://github.com/canaya2002/cfdi-mx/actions/workflows/ci.yml/badge.svg)](https://github.com/canaya2002/cfdi-mx/actions/workflows/ci.yml)
[![Sin dependencias](https://img.shields.io/badge/dependencias-0-brightgreen.svg)](#instalación)

Librería y CLI en Python para **leer, validar, resumir y exportar CFDI 4.0 y 3.3** (las facturas electrónicas en XML del SAT) **sin dependencias externas**.

## ¿Qué problema resuelve?

Los CFDI llegan como XML con espacios de nombres, complementos y montos que deben cuadrar entre sí. Cuando hay que revisar decenas o cientos de facturas, por ejemplo al cierre de mes o al conciliar contra la contabilidad, abrirlas una por una es lento y propenso a errores.

`cfdi-mx` convierte esos XML en datos estructurados de Python (con `Decimal` para todos los montos), revisa reglas básicas de consistencia y genera archivos CSV/JSON o un resumen fiscal por lote. Sirve para:

- Contadores y áreas administrativas que necesitan un concentrado de sus CFDI en Excel o Google Sheets.
- Desarrolladores que integran lectura de CFDI en automatizaciones, ERPs o tableros.
- Revisiones rápidas para detectar XML dañados, RFC mal capturados o totales que no cuadran.

> **Alcance:** `cfdi-mx` no sustituye la validación contra los XSD oficiales del SAT, la verificación del sello digital ni la consulta del estatus ante el SAT. Tampoco timbra ni cancela comprobantes.

## Características

- Lectura de CFDI **4.0** y lectura básica de **3.3** (UTF-8, con o sin BOM, y UTF-16), incluyendo el `TimbreFiscalDigital` (UUID, fecha de timbrado, proveedor de certificación).
- Montos siempre como `decimal.Decimal`, sin errores de punto flotante.
- Validaciones:
  - Versión (4.0 o 3.3) y tipo de comprobante (`I`, `E`, `T`, `N`, `P`).
  - Formato de RFC de emisor y receptor (persona moral de 12 caracteres, persona física de 13, fecha `AAMMDD` válida y RFC genéricos `XAXX010101000` / `XEXX010101000`).
  - UUID con formato y versión 4 en el timbre fiscal.
  - `SubTotal` contra la suma de `Importe` de los conceptos, con tolerancia de $0.01 por concepto (el redondeo puede acumularse).
  - `Total` contra `SubTotal - Descuento + TotalImpuestosTrasladados - TotalImpuestosRetenidos`, con tolerancia de redondeo de $0.01.
  - Totales de impuestos trasladados y retenidos contra la suma de sus nodos.
  - Advertencias útiles: comprobante sin timbre, `Importe` de concepto distinto de `Cantidad × ValorUnitario`, descuentos que no cuadran, moneda extranjera sin `TipoCambio`.
- Exportación a **JSON**, **CSV** (una fila por comprobante, UTF-8 con BOM para abrir directo en Excel) y **resumen por lote** (conteo, totales por tipo y moneda, IVA trasladado, ISR e IVA retenidos).
- Procesamiento por lotes: un XML dañado se reporta sin detener el resto.
- Solo biblioteca estándar: `xml.etree.ElementTree`, `dataclasses`, `decimal`, `argparse`, `csv`, `json`, `re`, `pathlib`.

## Instalación

Requiere Python 3.10 o superior.

```bash
pip install git+https://github.com/canaya2002/cfdi-mx.git
```

O desde una copia local del repositorio:

```bash
git clone https://github.com/canaya2002/cfdi-mx.git
cd cfdi-mx
pip install .
```

Para desarrollar y correr las pruebas:

```bash
pip install -e ".[dev]"
pytest -v
```

## Uso desde la terminal

El repositorio incluye CFDI sintéticos en `tests/fixtures/` que puedes usar para probar:

| Archivo | Escenario |
| ------- | --------- |
| `ingreso_iva.xml` | Factura de ingreso 4.0 válida con IVA 16 %. |
| `ingreso_descuento_retenciones.xml` | Ingreso con descuento y retenciones de ISR e IVA. |
| `ingreso_33.xml` | CFDI 3.3 válido. |
| `sin_timbre.xml` | Comprobante sin `TimbreFiscalDigital` (advertencia). |
| `errores_totales_rfc.xml` | RFC de emisor incompleto, UUID inválido, `SubTotal` y `Total` que no cuadran. |
| `malformado.xml` | XML mal formado que no se puede leer. |

### `parse`: ver los datos principales

```bash
cfdi-mx parse tests/fixtures/ingreso_descuento_retenciones.xml
```

```text
ingreso_descuento_retenciones.xml
  Versión:    4.0   Tipo: I   UUID: A1B2C3D4-E5F6-4A7B-8C9D-0E1F2A3B4C5D
  Emisor:     XAXX010101000  PRESTADOR DE SERVICIOS DE PRUEBA
  Receptor:   EKU9003173C9  CLIENTE DE PRUEBA SA DE CV
  Fecha:      2026-03-10T09:00:00   Moneda: MXN
  Conceptos:  1
  SubTotal:   10,000.00   Descuento: 500.00   Traslados: 1,520.00   Retenidos: 1,963.33
  Total:      9,056.67
```

Agrega `--json` para obtener el comprobante completo en JSON.

### `validate`: revisar consistencia

```bash
cfdi-mx validate tests/fixtures
```

```text
INVALIDO errores_totales_rfc.xml  1234-NO-ES-UUID
         [error ] RFC_INVALIDO: RFC 'EKU9003173' en Emisor.Rfc no tiene un formato válido (12 caracteres para persona moral, 13 para persona física).
         [error ] UUID_INVALIDO: El UUID '1234-NO-ES-UUID' no tiene el formato de 36 caracteres xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx.
         [error ] SUBTOTAL_INCONSISTENTE: SubTotal 1500.00 no coincide con la suma de importes de conceptos 1000.00.
         [error ] TOTAL_INCONSISTENTE: Total 1800.00 no coincide con SubTotal - Descuento + Traslados - Retenidos = 1660.00.
OK      ingreso_33.xml  0F1E2D3C-4B5A-4968-8776-655443322110
OK      ingreso_descuento_retenciones.xml  A1B2C3D4-E5F6-4A7B-8C9D-0E1F2A3B4C5D
OK      ingreso_iva.xml  5F3A2B1C-9D8E-4F70-A1B2-C3D4E5F60718
OK*     sin_timbre.xml
         [aviso ] SIN_TIMBRE: El comprobante no tiene TimbreFiscalDigital (no está timbrado o es un borrador).

Revisados: 5  Válidos: 4  Inválidos: 1  Con error de lectura: 1
```

`OK*` indica un comprobante válido con advertencias. El XML malformado se reporta en `stderr`:

```text
ERROR  tests/fixtures/malformado.xml: XML malformado: not well-formed (invalid token): line 4, column 2
```

### `summary`: resumen fiscal por lote

```bash
cfdi-mx summary tests/fixtures
```

```text
Comprobantes leídos: 5
Sin timbre fiscal:   1
Con error de lectura: 1

Por tipo de comprobante:
  I (Ingreso): 5  MXN  SubTotal 13,050.00  Total 12,654.67

Por moneda:
  MXN (5 comprobantes)
    SubTotal:        13,050.00
    Descuento:       500.00
    IVA trasladado:  1,928.00
    ISR retenido:    950.00
    IVA retenido:    1,013.33
    Total:           12,654.67
```

El resumen incluye todos los comprobantes que se pudieron leer, aunque tengan errores de validación. Los montos se agrupan por moneda para no sumar divisas distintas.

### `export`: generar CSV o JSON

```bash
cfdi-mx export tests/fixtures --format csv -o cfdi.csv
cfdi-mx export tests/fixtures --format json -o cfdi.json
```

```text
Exportados 5 comprobante(s) a cfdi.csv (csv).
```

```csv
archivo,uuid,version,serie,folio,fecha,fecha_timbrado,tipo_de_comprobante,moneda,tipo_cambio,emisor_rfc,emisor_nombre,receptor_rfc,receptor_nombre,uso_cfdi,subtotal,descuento,iva_trasladado,total_trasladados,isr_retenido,iva_retenido,total_retenidos,total,metodo_pago,forma_pago
ingreso_iva.xml,5F3A2B1C-9D8E-4F70-A1B2-C3D4E5F60718,4.0,A,1001,2026-03-02T10:15:00,2026-03-02T10:16:05,I,MXN,,EKU9003173C9,EMISOR DE PRUEBA SA DE CV,XAXX010101000,PUBLICO EN GENERAL,S01,1000.00,,160.00,160.00,0,0,0,1160.00,PUE,03
```

También puedes ejecutarlo como módulo: `python -m cfdi_mx summary tests/fixtures`.

### Códigos de salida

| Código | Significado |
| ------ | ----------- |
| `0` | Todo se leyó y, en `validate`, todos los comprobantes son válidos. |
| `1` | Algún XML no se pudo leer o algún comprobante resultó inválido. |
| `2` | La ruta no existe, el directorio no contiene XML o los argumentos son incorrectos. |

Esto permite usar `cfdi-mx validate` dentro de scripts o pipelines.

## Uso como librería Python

```python
from cfdi_mx import parse_cfdi, parse_directory, validate_cfdi, summarize_batch, export_csv

# Leer un CFDI
cfdi = parse_cfdi("tests/fixtures/ingreso_descuento_retenciones.xml")
print(cfdi.emisor.rfc, cfdi.total, cfdi.uuid)
# XAXX010101000 9056.67 A1B2C3D4-E5F6-4A7B-8C9D-0E1F2A3B4C5D

# Validar
resultado = validate_cfdi(cfdi)
print(resultado.is_valid)  # True
for issue in resultado.issues:
    print(issue.severity, issue.code, issue.message)

# Leer un directorio completo (los XML dañados se devuelven aparte)
comprobantes, errores = parse_directory("tests/fixtures")
print(len(comprobantes), len(errores))  # 5 1

# Resumen por lote
resumen = summarize_batch(comprobantes)
print(resumen["por_moneda"]["MXN"]["iva_trasladado"])  # 1928.00

# Exportar a CSV
export_csv(comprobantes, "cfdi.csv")
```

Para obtener JSON:

```python
from cfdi_mx import to_json

print(to_json(cfdi))
```

Los montos se serializan como texto (`"9056.67"`) para conservar la precisión decimal.

## Arquitectura

```mermaid
flowchart LR
    XML["CFDI XML<br/>(archivo o directorio)"] --> P["parser.py<br/>parse_cfdi / parse_directory"]
    P --> M["models.py<br/>Comprobante, Concepto,<br/>Impuestos, TimbreFiscalDigital"]
    M --> V["validator.py<br/>validate_cfdi"]
    M --> E["exporter.py<br/>JSON · CSV · summarize_batch"]
    V --> CLI["cli.py<br/>parse · validate · summary · export"]
    E --> CLI
    P --> CLI
```

| Módulo | Responsabilidad |
| ------ | --------------- |
| `models.py` | Dataclasses tipadas: `Comprobante`, `Emisor`, `Receptor`, `Concepto`, `Impuesto`, `Impuestos`, `TimbreFiscalDigital`, `ValidationIssue`, `ValidationResult`. |
| `parser.py` | Lectura del XML sin depender de prefijos de espacio de nombres; conversión de montos a `Decimal`; extracción del timbre fiscal. |
| `validator.py` | Reglas de versión, RFC, UUID, tipo de comprobante y consistencia de importes; separa errores de advertencias. |
| `exporter.py` | Conversión a diccionario/JSON, CSV tabular y resumen agregado por lote. |
| `cli.py` | Subcomandos `parse`, `validate`, `summary` y `export`. |

```text
cfdi-mx/
├── src/cfdi_mx/
│   ├── __init__.py
│   ├── __main__.py
│   ├── cli.py
│   ├── exporter.py
│   ├── models.py
│   ├── parser.py
│   └── validator.py
├── tests/
│   ├── fixtures/        # CFDI sintéticos
│   ├── test_cli.py
│   ├── test_exporter.py
│   ├── test_parser.py
│   └── test_validator.py
├── .github/workflows/ci.yml
├── pyproject.toml
├── LICENSE
└── README.md
```

## Pruebas

```bash
pytest -v
```

Las pruebas cubren el parser (CFDI 4.0, 3.3, BOM, XML malformado, montos inválidos), el validador (RFC, UUID v4, totales, tolerancias y advertencias), los exportadores y los cuatro subcomandos del CLI. Todos los fixtures usan datos sintéticos y RFC de prueba públicos del SAT.

La integración continua ejecuta la suite en Python 3.10, 3.11 y 3.12.

## Limitaciones conocidas

- No valida contra los XSD del SAT ni verifica sellos digitales o la cadena original.
- No interpreta complementos distintos del `TimbreFiscalDigital` (por ejemplo, nómina, pagos o carta porte). En comprobantes de pago (`P`) y traslado (`T`), si el `Total` es distinto de 0 se emite una **advertencia**, no un error.
- La validación de RFC revisa el formato, no que el RFC exista en el padrón del SAT.

## Licencia

Distribuido bajo la licencia [MIT](LICENSE).

## Autor

Desarrollado por **Carlos Anaya Ruiz**, consultoría de software.
Sitio: [https://www.carlosanayaruiz.com](https://www.carlosanayaruiz.com)

Carlos Anaya Ruiz — fundador de la consultora de software, automatización e IA en Ciudad de México (desde mayo 2024; 40 proyectos, 25 empresas, USD 150K, más de 25,000 seguidores en redes)

Enlaces: [https://www.carlosanayaruiz.com/es/enlaces?src=gh](https://www.carlosanayaruiz.com/es/enlaces?src=gh)
