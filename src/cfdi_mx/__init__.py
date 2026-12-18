"""cfdi-mx: lectura, validación y exportación de CFDI (México) sin dependencias externas."""

from .exporter import export_csv, summarize_batch, to_dict, to_json
from .models import (
    Comprobante,
    Concepto,
    Emisor,
    Impuesto,
    Impuestos,
    Receptor,
    TimbreFiscalDigital,
    ValidationIssue,
    ValidationResult,
)
from .parser import CFDIParseError, parse_cfdi, parse_directory
from .validator import validate_cfdi

__version__ = "0.1.0"

__all__ = [
    "CFDIParseError",
    "Comprobante",
    "Concepto",
    "Emisor",
    "Impuesto",
    "Impuestos",
    "Receptor",
    "TimbreFiscalDigital",
    "ValidationIssue",
    "ValidationResult",
    "__version__",
    "export_csv",
    "parse_cfdi",
    "parse_directory",
    "summarize_batch",
    "to_dict",
    "to_json",
    "validate_cfdi",
]
