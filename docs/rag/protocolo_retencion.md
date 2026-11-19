# Protocolo Interno de Retención y Gestión de Reclamos · Properati Argentina

> [!IMPORTANT]
> **Nota de Transparencia y Justificación Metodológica (Laboratorio Integrador):**
> Este documento normativo es una **suposición de trabajo sintetizada con asistencia de Inteligencia Artificial (IA)** por el equipo *Small-Table* para la Situación 7 (*Reclamos urgentes de inmobiliarias*, Área de Cuentas y Retención).
> 
> **Justificación de su incorporación:**
> En un entorno productivo real, un equipo de Cuentas y Retención no solo analiza reclamos y métricas en bases de datos (SQL), sino que opera guiado por manuales de procedimientos, acuerdos de nivel de servicio (SLAs) y matrices de compensación comercial. Dado que el paquete de datos original provisto para el laboratorio contenía únicamente tablas estructuradas y texto libre de reclamos (`reclamos.csv`), y amparados en la pauta de la consigna (*"Pueden sumar otros textos de su situación si los justifican"*), construimos este documento de referencia para posibilitar la evaluación de un sistema **RAG (Retrieval-Augmented Generation)** con **control estricto de vigencia temporal y versiones documentales** (Versión 1.0 Obsoleta de 2025 vs. Versión 2.0 Vigente de 2026), insumo que además resultará indispensable para el agente autónomo de la Entrega 5.

---

## Índice General

1. [Objetivo y Alcance](#1-objetivo-y-alcance)
2. [Control de Versiones y Vigencia](#2-control-de-versiones-y-vigencia)
3. [Versión 2.0 (Vigente · Desde 02-ene-2026)](#3-versión-20-vigente--desde-02-ene-2026)
   - 3.1 [Nuevos Acuerdos de Nivel de Servicio (SLAs de Retención)](#31-nuevos-acuerdos-de-nivel-de-servicio-slas-de-retención)
   - 3.2 [Matriz de Beneficios y Acciones de Retención por Plan](#32-matriz-de-beneficios-y-acciones-de-retención-por-plan)
   - 3.3 [Protocolo de Contacto Proactivo (Llamadas Matutinas)](#33-protocolo-de-contacto-proactivo-llamadas-matutinas)
   - 3.4 [Políticas de Facturación, Descuentos y Congelamiento Tarifario](#34-políticas-de-facturación-descuentos-y-congelamiento-tarifario)
   - 3.5 [Matriz de Escalamiento](#35-matriz-de-escalamiento)
4. [Versión 1.0 (Obsoleta / Derogada · 15-ene-2025 a 31-dic-2025)](#4-versión-10-obsoleta--derogada--15-ene-2025-a-31-dic-2025)
   - 4.1 [SLAs Históricos (Superados)](#41-slas-históricos-superados)
   - 4.2 [Restricciones Históricas de Compensación (Superadas)](#42-restricciones-históricas-de-compensación-superadas)
5. [Preguntas Frecuentes para Ejecutivos de Cuenta (FAQ)](#5-preguntas-frecuentes-para-ejecutivos-de-cuenta-faq)

---

## 1. Objetivo y Alcance

Este protocolo establece los lineamientos operativos, niveles de servicio y facultades comerciales para los ejecutivos del **Área de Cuentas y Retención** de Properati Argentina, con el propósito de mitigar la fuga de clientes (*churn*), priorizar reclamos críticos de inmobiliarias activas y brindar una atención personalizada y resolutiva.

Aplica a todas las inmobiliarias con cuenta activa en los planes **Oro**, **Plata**, **Bronce** y **Básico** a nivel nacional.

---

## 2. Control de Versiones y Vigencia

| Versión | Fecha de Publicación | Estado | Ámbito de Vigencia | Motivo del Cambio |
| :--- | :--- | :--- | :--- | :--- |
| **v2.0** | **02-ene-2026** | **VIGENTE** | **Desde el 02-ene-2026 en adelante** | Reestructuración integral tras auditoría de bajas 2025. Reducción de SLAs a 24hs, ampliación de descuentos al 30% y creación del programa de bonificación de avisos destacados. |
| **v1.0** | **15-ene-2025** | **OBSOLETA / DEROGADA** | **Del 15-ene-2025 al 31-dic-2025** | Versión fundacional. Reemplazada por v2.0 debido a demoras excesivas (SLAs de 72hs) y rigidez en compensaciones que aceleraron la pérdida de cuentas clave. |

> [!WARNING]
> Cualquier consulta normativa debe responderse con los lineamientos de la **Versión 2.0 (Vigente)**. La **Versión 1.0** solo se conserva con fines de auditoría histórica y comparación de desempeño.

---

## 3. Versión 2.0 (Vigente · Desde 02-ene-2026)

### 3.1 Nuevos Acuerdos de Nivel de Servicio (SLAs de Retención)

Para evitar la fuga de inmobiliarias antes de recibir atención, los tiempos máximos para el **primer contacto humano resolutivo** son:

- **Prioridad Urgente / Crítica:** **Máximo 24 horas hábiles** (contacto antes del día siguiente). Todo reclamo de prioridad urgente ingresado durante la jornada laboral debe ser derivado a la agenda de llamadas prioritarias de la mañana siguiente.
- **Prioridad Alta:** **Máximo 48 horas hábiles**.
- **Prioridad Media:** **Máximo 72 horas hábiles**.
- **Prioridad Baja:** **Máximo 5 días hábiles** (120 horas).

*Nota:* Si una inmobiliaria presenta reclamos no resueltos por caída masiva de visibilidad de avisos o fallas en la sincronización de leads/consultas, se clasifica automáticamente como de atención Urgente, independientemente de la categoría original cargada.

---

### 3.2 Matriz de Beneficios y Acciones de Retención por Plan

Los ejecutivos de Cuentas y Retención tienen facultades delegadas directas para aplicar las siguientes acciones de retención según el plan de la inmobiliaria:

| Plan de la Cuenta | Descuento Máximo en Tarifa | Plazo Máximo del Descuento | Bonificación de Avisos Destacados | Asignación de Ejecutivo Dedicado |
| :--- | :--- | :--- | :--- | :--- |
| **Plan Oro / Platino** | **Hasta 30% off** | 3 a 6 meses de facturación | Paquete de hasta 20 avisos *Súper Destacados* por 60 días | Sí, ejecutivo de retención asignado exclusivo |
| **Plan Plata** | **Hasta 20% off** | 3 meses de facturación | Paquete de hasta 10 avisos *Destacados* por 45 días | No (atención por equipo senior de retención) |
| **Plan Bronce** | **Hasta 10% off** | 2 meses de facturación | Paquete de 3 avisos *Destacados* por 30 días | No |
| **Plan Básico / Estándar** | **Hasta 5% off** | 1 mes de facturación | 1 aviso *Destacado* por 15 días | No |

---

### 3.3 Protocolo de Contacto Proactivo (Llamadas Matutinas)

1. **Capacidad operativa:** Cada ejecutivo de retención dispone de una capacidad diaria de **hasta 10 llamadas de calidad por mañana**.
2. **Preparación de la llamada:** Antes de llamar a la inmobiliaria, el ejecutivo debe revisar:
   - Antigüedad de la cuenta y tarifa mensual actual en ARS.
   - Historial de reclamos abiertos en los últimos 30 días.
   - Volumen de consultas de interesados recibidas en el último mes vs. promedio histórico.
3. **Canal de comunicación:**
   - Primer intento: Llamada telefónica directa al titular o responsable de cuenta de la inmobiliaria.
   - Segundo intento (en caso de no responder): Mensaje personalizado vía WhatsApp Business oficial de Properati Retención, adjuntando número de ticket y ofreciendo agendar llamada en el día.
   - Tercer intento: Correo formal de retención con el detalle del reclamo y propuesta de solución preliminar.

---

### 3.4 Políticas de Facturación, Descuentos y Congelamiento Tarifario

- **Congelamiento de tarifa por reclamos arancelarios:** Cuando el reclamo se deba a discrepancias por aumentos de precio o desfasajes inflacionarios, el ejecutivo puede autorizar un congelamiento de tarifa en pesos argentinos (ARS) por un plazo de **hasta 90 días corridos**.
- **Reembolsos y notas de crédito:** No se emiten transferencias en efectivo ni reversiones bancarias directas. Todo reintegro se procesa como **Nota de Crédito** imputable a la siguiente factura emitida.
- **Cancelación anticipada de baja:** Si la inmobiliaria solicitó la rescisión formal pero no ha transcurrido la fecha de baja efectiva, la aceptación de cualquiera de los beneficios del plan reactiva automáticamente la cuenta por un ciclo mínimo de 3 meses.

---

### 3.5 Matriz de Escalamiento

- **Nivel 1 (Ejecutivo de Retención):** Autorizado a otorgar descuentos y paquetes de avisos hasta los topes fijados en la tabla 3.2.
- **Nivel 2 (Coordinador / Líder de Cuentas y Retención):** Autorizado para planes Oro con reclamos que superen los 30 días sin solución técnica, con posibilidad de otorgar hasta 40% de descuento y bonificación de 30 días de suscripción completa.
- **Nivel 3 (Gerencia Comercial & Operaciones):** Interviene ante amenazas fundadas de acciones legales o reclamos que involucren más de 5 sucursales de una misma red inmobiliaria.

---

## 4. Versión 1.0 (Obsoleta / Derogada · 15-ene-2025 a 31-dic-2025)

> [!CAUTION]
> **ESTA VERSIÓN YA NO TIENE VIGENCIA OPERATIVA.**
> Se incluye en este repositorio exclusivamente como material de comparación histórica para evaluar la capacidad de los modelos de información (RAG) de discernir normativas vigentes frente a lineamientos derogados.

### 4.1 SLAs Históricos (Superados)

- Reclamos de Prioridad Alta / Urgente: Primer contacto en un plazo máximo de **72 horas hábiles** (3 días).
- Reclamos de Prioridad Media: Primer contacto en **5 días hábiles**.
- Reclamos de Prioridad Baja: Primer contacto en **10 días hábiles**.

*(Deficiencia detectada: Este plazo prolongado provocaba que el 18% de las inmobiliarias iniciaran trámites de rescisión de servicio antes de recibir el primer contacto).*

### 4.2 Restricciones Históricas de Compensación (Superadas)

- Descuento comercial máximo: Tope del **10%** por única vez en la factura siguiente, aplicable únicamente a cuentas del Plan Oro. Para cuentas de Plan Plata o inferiores no se permitía otorgar ningún descuento monetario.
- Bonificación de avisos: Máximo 5 avisos simples por 15 días, únicamente si la caída del portal duraba más de 48 horas continuas.
- Canales de contacto: Prohibido expresamente el uso de mensajería instantánea (WhatsApp); el contacto se limitaba a correo electrónico general de soporte.

---

## 5. Preguntas Frecuentes para Ejecutivos de Cuenta (FAQ)

**P1: ¿Qué descuento puedo ofrecerle a una inmobiliaria del Plan Oro que amenaza con darse de baja por falta de consultas?**  
*R (v2.0 Vigente):* Puedes ofrecerle hasta un 30% de descuento en su tarifa mensual por un período de 3 a 6 meses, más un paquete de hasta 20 avisos Súper Destacados bonificados por 60 días para reactivar su volumen de contactos.

**P2: ¿Cuánto tiempo tengo para contactar a una inmobiliaria con un reclamo categorizado como 'Urgente'?**  
*R (v2.0 Vigente):* El plazo máximo es de **24 horas hábiles** (antes del inicio de la jornada siguiente). *Nota histórica: En 2025 el plazo era de 72 horas, pero esa política fue derogada.*

**P3: ¿Se pueden devolver fondos a la cuenta bancaria de la inmobiliaria ante una sobrefacturación?**  
*R (v2.0 Vigente):* No. La política vigente prohíbe las devoluciones monetarias directas; toda compensación se liquida a través de Notas de Crédito aplicables a los períodos subsiguientes de facturación.

**P4: Si una inmobiliaria de Plan Bronce reclama por fallas técnicas reiteradas, ¿qué beneficio tengo autorizado?**  
*R (v2.0 Vigente):* Tienes autorización para otorgar hasta un 10% de descuento en la tarifa mensual por 2 meses y un paquete de 3 avisos destacados sin costo durante 30 días.
