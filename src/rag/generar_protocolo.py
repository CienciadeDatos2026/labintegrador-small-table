"""Script generador reproducible del protocolo interno de retención (Situación 7).

Nota de transparencia:
Este script genera de forma determinista el corpus sintético del protocolo interno de
retención de Properati Argentina (v1.0 2025 obsoleta y v2.0 2026 vigente), diseñado con
asistencia de IA como suposición de trabajo para el Laboratorio Integrador (Área de
Cuentas y Retención). Permite:
1. Documentar y reproducir exactamente los datos agregados al repositorio.
2. Ingresar el corpus por la arquitectura Medallion (Bronze -> Silver -> Gold) en Databricks.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

RAIZ_REPO = Path(__file__).resolve().parents[2]
RUTA_RAW_JSONL_DEFECTO = (
    RAIZ_REPO / "data" / "raw" / "protocolo_retencion" / "protocolo_retencion.jsonl"
)


def generar_registros_protocolo() -> list[dict[str, Any]]:
    """Devuelve las secciones crudas del protocolo (v2.0 vigente + v1.0 obsoleta)."""
    return [
        {
            "id_documento": "proto_v2_01_objetivo",
            "fuente": "protocolo_retencion.md",
            "version_raw": "v2.0",
            "estado_raw": "VIGENTE",
            "fecha_publicacion": "2026-01-02",
            "seccion": "1. Objetivo y Alcance",
            "texto_crudo": (
                "## 1. Objetivo y Alcance\n"
                "Este protocolo establece los lineamientos operativos, niveles de servicio y "
                "facultades comerciales para los ejecutivos del Área de Cuentas y Retención "
                "de Properati Argentina, con el propósito de mitigar la fuga de clientes (churn), "
                "priorizar reclamos críticos de inmobiliarias activas y brindar una atención "
                "personalizada y resolutiva. Aplica a todas las inmobiliarias activas en los "
                "planes Oro, Plata, Bronce y Básico a nivel nacional."
            ),
        },
        {
            "id_documento": "proto_v2_02_versiones",
            "fuente": "protocolo_retencion.md",
            "version_raw": "v2.0",
            "estado_raw": "VIGENTE",
            "fecha_publicacion": "2026-01-02",
            "seccion": "2. Control de Versiones y Vigencia",
            "texto_crudo": (
                "## 2. Control de Versiones y Vigencia\n"
                "v2.0 (02-ene-2026, VIGENTE): Reestructuración integral tras auditoría de bajas "
                "2025. Reducción de SLAs a 24hs, ampliación de descuentos al 30% y programa de "
                "bonificación de avisos destacados.\n"
                "v1.0 (15-ene-2025 a 31-dic-2025, OBSOLETA / DEROGADA): Versión fundacional "
                "reemplazada por v2.0 debido a demoras excesivas (SLAs de 72hs) y rigidez en "
                "compensaciones."
            ),
        },
        {
            "id_documento": "proto_v2_03_slas",
            "fuente": "protocolo_retencion.md",
            "version_raw": "v2.0",
            "estado_raw": "VIGENTE",
            "fecha_publicacion": "2026-01-02",
            "seccion": "3. Versión 2.0 (Vigente) > 3.1 Nuevos Acuerdos de Nivel de Servicio (SLAs de Retención)",
            "texto_crudo": (
                "### 3.1 Nuevos Acuerdos de Nivel de Servicio (SLAs de Retención)\n"
                "Tiempos máximos vigentes para el primer contacto humano resolutivo:\n"
                "- Prioridad Urgente / Crítica: Máximo 24 horas hábiles (contacto antes del día "
                "siguiente, derivado a la agenda de llamadas prioritarias de la mañana siguiente).\n"
                "- Prioridad Alta: Máximo 48 horas hábiles.\n"
                "- Prioridad Media: Máximo 72 horas hábiles.\n"
                "- Prioridad Baja: Máximo 5 días hábiles (120 horas).\n"
                "Nota: Si una inmobiliaria presenta caída masiva de visibilidad de avisos o fallas "
                "en la sincronización de leads/consultas, se clasifica automáticamente como Urgente."
            ),
        },
        {
            "id_documento": "proto_v2_04_matriz_beneficios",
            "fuente": "protocolo_retencion.md",
            "version_raw": "v2.0",
            "estado_raw": "VIGENTE",
            "fecha_publicacion": "2026-01-02",
            "seccion": "3. Versión 2.0 (Vigente) > 3.2 Matriz de Beneficios y Acciones de Retención por Plan",
            "texto_crudo": (
                "### 3.2 Matriz de Beneficios y Acciones de Retención por Plan\n"
                "Equivalencia alineada a los planes de la capa Gold (`Premium`, `Profesional`, `Básico`):\n"
                "- Plan Premium (nivel Oro / Platino): Hasta 30% off en tarifa mensual por 3 a 6 meses; paquete de "
                "hasta 20 avisos Súper Destacados por 60 días; ejecutivo de retención dedicado.\n"
                "- Plan Profesional (nivel Plata): Hasta 20% off por 3 meses; paquete de hasta 10 avisos Destacados "
                "por 45 días; atención por equipo senior de retención.\n"
                "- Plan Básico (niveles Bronce / Estándar): Hasta 10% off por 2 meses; paquete de hasta 3 avisos "
                "Destacados por 30 días (en cuentas de menor antigüedad: 5% por 1 mes y 1 aviso por 15 días)."
            ),
        },
        {
            "id_documento": "proto_v2_05_llamadas_matutinas",
            "fuente": "protocolo_retencion.md",
            "version_raw": "v2.0",
            "estado_raw": "VIGENTE",
            "fecha_publicacion": "2026-01-02",
            "seccion": "3. Versión 2.0 (Vigente) > 3.3 Protocolo de Contacto Proactivo (Llamadas Matutinas)",
            "texto_crudo": (
                "### 3.3 Protocolo de Contacto Proactivo (Llamadas Matutinas)\n"
                "1. Capacidad operativa: Hasta 10 llamadas de calidad por mañana por ejecutivo.\n"
                "2. Preparación: Revisar antigüedad, tarifa mensual ARS, historial de reclamos "
                "abiertos de los últimos 30 días y volumen de consultas vs promedio histórico.\n"
                "3. Orden de canales: 1) Llamada telefónica directa; 2) Mensaje personalizado vía "
                "WhatsApp Business oficial de Properati Retención; 3) Correo formal de retención."
            ),
        },
        {
            "id_documento": "proto_v2_06_facturacion",
            "fuente": "protocolo_retencion.md",
            "version_raw": "v2.0",
            "estado_raw": "VIGENTE",
            "fecha_publicacion": "2026-01-02",
            "seccion": "3. Versión 2.0 (Vigente) > 3.4 Políticas de Facturación, Descuentos y Congelamiento Tarifario",
            "texto_crudo": (
                "### 3.4 Políticas de Facturación, Descuentos y Congelamiento Tarifario\n"
                "- Congelamiento tarifario: Ante reclamos por aumentos de precio o desfasajes "
                "inflacionarios, el ejecutivo puede congelar la tarifa en ARS por hasta 90 días corridos.\n"
                "- Reembolsos y notas de crédito: No se emiten transferencias en efectivo ni "
                "reversiones bancarias directas. Todo reintegro se liquida como Nota de Crédito "
                "imputable a la siguiente factura.\n"
                "- Cancelación anticipada de baja: Aceptar beneficios reactiva la cuenta por 3 meses."
            ),
        },
        {
            "id_documento": "proto_v2_07_escalamiento",
            "fuente": "protocolo_retencion.md",
            "version_raw": "v2.0",
            "estado_raw": "VIGENTE",
            "fecha_publicacion": "2026-01-02",
            "seccion": "3. Versión 2.0 (Vigente) > 3.5 Matriz de Escalamiento",
            "texto_crudo": (
                "### 3.5 Matriz de Escalamiento\n"
                "- Nivel 1 (Ejecutivo de Retención): Autorizado hasta los topes de la tabla 3.2.\n"
                "- Nivel 2 (Coordinador / Líder de Cuentas y Retención): Planes Oro con reclamos "
                "de más de 30 días sin solución técnica; puede otorgar hasta 40% de descuento y "
                "bonificación de 30 días de suscripción completa.\n"
                "- Nivel 3 (Gerencia Comercial & Operaciones): Amenazas fundadas de acciones "
                "legales o reclamos de más de 5 sucursales de una misma red inmobiliaria."
            ),
        },
        {
            "id_documento": "proto_v1_08_slas_obsoletos",
            "fuente": "protocolo_retencion.md",
            "version_raw": "v1.0",
            "estado_raw": "OBSOLETA",
            "fecha_publicacion": "2025-01-15",
            "seccion": "4. Versión 1.0 (Obsoleta) > 4.1 SLAs Históricos (Superados)",
            "texto_crudo": (
                "### 4.1 SLAs Históricos (Superados - DEROGADA)\n"
                "Versión 1.0 (15-ene-2025 a 31-dic-2025, sin vigencia operativa):\n"
                "- Reclamos Alta / Urgente: Primer contacto en un plazo máximo de 72 horas hábiles.\n"
                "- Reclamos Media: 5 días hábiles.\n"
                "- Reclamos Baja: 10 días hábiles."
            ),
        },
        {
            "id_documento": "proto_v1_09_restricciones_obsoletas",
            "fuente": "protocolo_retencion.md",
            "version_raw": "v1.0",
            "estado_raw": "OBSOLETA",
            "fecha_publicacion": "2025-01-15",
            "seccion": "4. Versión 1.0 (Obsoleta) > 4.2 Restricciones Históricas de Compensación (Superadas)",
            "texto_crudo": (
                "### 4.2 Restricciones Históricas de Compensación (Superadas - DEROGADA)\n"
                "- Descuento máximo: Tope del 10% por única vez solo para Plan Oro (prohibido en "
                "Plan Plata o inferiores).\n"
                "- Bonificación de avisos: Máximo 5 avisos simples por 15 días solo ante caídas >48hs.\n"
                "- Canales de contacto: Prohibido expresamente el uso de WhatsApp; solo correo electrónico."
            ),
        },
        {
            "id_documento": "proto_v2_10_faq",
            "fuente": "protocolo_retencion.md",
            "version_raw": "v2.0",
            "estado_raw": "VIGENTE",
            "fecha_publicacion": "2026-01-02",
            "seccion": "5. Preguntas Frecuentes para Ejecutivos de Cuenta (FAQ)",
            "texto_crudo": (
                "## 5. Preguntas Frecuentes (FAQ - v2.0 Vigente)\n"
                "P1 (Plan Oro): Hasta 30% de descuento por 3 a 6 meses y 20 avisos Súper Destacados por 60 días.\n"
                "P2 (SLA Urgente): Máximo 24 horas hábiles (en 2025 eran 72 horas, política derogada).\n"
                "P3 (Sobrefacturación): Prohibidas las devoluciones bancarias; se liquida con Nota de Crédito.\n"
                "P4 (Plan Bronce): Hasta 10% de descuento por 2 meses y 3 avisos destacados por 30 días."
            ),
        },
    ]


def escribir_protocolo_raw(ruta_salida: str | Path | None = None) -> Path:
    """Escribe el archivo crudo JSONL listo para ingesta Bronze."""
    destino = Path(ruta_salida) if ruta_salida is not None else RUTA_RAW_JSONL_DEFECTO
    destino.parent.mkdir(parents=True, exist_ok=True)
    registros = generar_registros_protocolo()
    with destino.open("w", encoding="utf-8") as archivo:
        for reg in registros:
            archivo.write(json.dumps(reg, ensure_ascii=False) + "\n")
    return destino


if __name__ == "__main__":
    salida = escribir_protocolo_raw()
    print(f"Protocolo crudo generado en: {salida} ({len(generar_registros_protocolo())} secciones)")
