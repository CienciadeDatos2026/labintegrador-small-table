"""Orquestador del asistente Text-to-SQL sobre la capa Gold de Databricks.

Ciclo completo con observabilidad:
1. Construye el prompt con el contrato Gold (+ muestras dinámicas si están disponibles).
2. Genera una consulta Spark SQL con el LLM.
3. Valida la consulta en capas (`seguridad.validar_sql`): solo lectura, tablas Gold y LIMIT.
4. Ejecuta la consulta en Databricks (o en un ejecutor inyectado para pruebas).
5. Si falla la validación o la ejecución en Spark, realimenta el error al LLM para
   autocorrección hasta `max_reintentos`.
6. Opcionalmente sintetiza una respuesta en lenguaje natural estrictamente basada en
   los datos devueltos.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import json
import time
from typing import Any, Callable

from .cliente_llm import ClienteLLM, RespuestaLLM
from .contrato import cargar_contrato, renderizar_contexto_prompt, tablas_permitidas
from .seguridad import LIMIT_MAXIMO_DEFECTO, ResultadoValidacion, validar_sql

EjecutorSQL = Callable[[str], tuple[list[str], list[dict[str, Any]]]]


@dataclass
class IntentoSQL:
    """Registro trazable de cada intento de generación/validación/ejecución."""

    numero: int
    sql_crudo: str
    sql_seguro: str | None = None
    errores_validacion: list[str] = field(default_factory=list)
    error_ejecucion: str | None = None
    latencia_llm_ms: int = 0
    latencia_sql_ms: int = 0


@dataclass
class ResultadoConsultaSQL:
    """Resultado completo y auditable de una pregunta al asistente Text-to-SQL."""

    pregunta: str
    exito: bool
    sql_final: str | None = None
    columnas: list[str] = field(default_factory=list)
    filas: list[dict[str, Any]] = field(default_factory=list)
    respuesta_natural: str | None = None
    intentos: list[IntentoSQL] = field(default_factory=list)
    error_final: str | None = None
    modelo: str | None = None


def crear_ejecutor_spark(spark: Any) -> EjecutorSQL:
    """Envuelve una sesión de Spark/Databricks Connect como ejecutor de solo lectura."""

    def _ejecutar(sql_seguro: str) -> tuple[list[str], list[dict[str, Any]]]:
        df = spark.sql(sql_seguro)
        columnas = list(df.columns)
        filas = [fila.asDict(recursive=True) for fila in df.collect()]
        return columnas, filas

    return _ejecutar


class AsistenteTextToSQL:
    """Asistente Text-to-SQL con validación de seguridad y autocorrección."""

    def __init__(
        self,
        *,
        catalogo: str,
        cliente_llm: ClienteLLM | Any,
        ejecutor_sql: EjecutorSQL | None = None,
        spark: Any | None = None,
        contrato: dict[str, Any] | None = None,
        valores_ejemplo: dict[str, Any] | None = None,
        limite_maximo: int = LIMIT_MAXIMO_DEFECTO,
        max_reintentos: int = 2,
    ) -> None:
        if ejecutor_sql is None and spark is not None:
            ejecutor_sql = crear_ejecutor_spark(spark)
        if ejecutor_sql is None:
            raise ValueError("Debés pasar `spark` o un `ejecutor_sql` para ejecutar consultas.")

        self.catalogo = catalogo.strip()
        self.cliente_llm = cliente_llm
        self.ejecutor_sql = ejecutor_sql
        self.contrato = contrato if contrato is not None else cargar_contrato()
        self.valores_ejemplo = valores_ejemplo
        self.limite_maximo = int(limite_maximo)
        self.max_reintentos = int(max_reintentos)
        self.tablas_gold = tablas_permitidas(self.contrato)
        self.esquema = self.contrato.get("esquema", "gold")

        self.contexto_esquema = renderizar_contexto_prompt(
            catalogo=self.catalogo,
            contrato=self.contrato,
            valores_ejemplo=self.valores_ejemplo,
        )

    def _prompt_sistema_sql(self) -> str:
        return (
            "Sos un experto en Spark SQL (Databricks Unity Catalog) que traduce preguntas "
            "de negocio del área de Cuentas y Retención de Properati en una única consulta SQL "
            "de solo lectura.\n\n"
            "Instrucciones estrictas:\n"
            "1. Devolvé ÚNICAMENTE la consulta SQL válida (sin explicaciones ni texto extra).\n"
            "2. Usá siempre nombres totalmente calificados: "
            f"{self.catalogo}.{self.esquema}.<tabla>.\n"
            "3. Usá exclusivamente tablas, columnas y valores definidos en el contrato.\n"
            "4. Nunca uses DDL/DML ni múltiples sentencias.\n"
            f"5. Incluí un LIMIT <= {self.limite_maximo} cuando devuelvas filas detalladas.\n\n"
            f"{self.contexto_esquema}"
        )

    def _prompt_correccion(
        self,
        pregunta: str,
        sql_fallido: str,
        motivo_error: str,
    ) -> str:
        return (
            f"Pregunta original del usuario:\n{pregunta}\n\n"
            f"La consulta SQL anterior falló:\n```sql\n{sql_fallido}\n```\n\n"
            f"Error reportado:\n{motivo_error}\n\n"
            "Corregí la consulta respetando el contrato Gold y devolvé ÚNICAMENTE el SQL corregido."
        )

    def _redactar_respuesta(
        self,
        pregunta: str,
        sql_final: str,
        columnas: list[str],
        filas: list[dict[str, Any]],
    ) -> str:
        muestra = filas[:25]
        prompt_sistema = (
            "Sos un analista de datos del área de Cuentas y Retención de Properati. "
            "Respondé en español de forma clara, concisa y ejecutiva usando EXCLUSIVAMENTE "
            "los datos devueltos por la consulta SQL. No inventes cifras ni conclusiones "
            "que no estén en la tabla. Si la tabla está vacía, indicalo explícitamente."
        )
        prompt_usuario = (
            f"Pregunta: {pregunta}\n\n"
            f"SQL ejecutado:\n```sql\n{sql_final}\n```\n\n"
            f"Columnas: {columnas}\n"
            f"Cantidad total de filas devueltas: {len(filas)}\n"
            f"Datos (hasta 25 filas):\n{json.dumps(muestra, ensure_ascii=False, default=str)}"
        )
        resp: RespuestaLLM = self.cliente_llm.generar(
            prompt_usuario,
            prompt_sistema=prompt_sistema,
            temperatura=0.1,
            max_tokens=700,
        )
        return resp.texto

    def consultar(
        self,
        pregunta: str,
        *,
        redactar_respuesta: bool = True,
    ) -> ResultadoConsultaSQL:
        """Ejecuta el ciclo completo Text-to-SQL con validación y autocorrección."""
        prompt_sistema = self._prompt_sistema_sql()
        prompt_actual = f"Pregunta de negocio:\n{pregunta}\n\nDevolvé únicamente la consulta Spark SQL."

        intentos: list[IntentoSQL] = []
        modelo_usado: str | None = None

        for num_intento in range(1, self.max_reintentos + 2):
            resp_llm: RespuestaLLM = self.cliente_llm.generar(
                prompt_actual,
                prompt_sistema=prompt_sistema,
                temperatura=0.0,
                max_tokens=900,
            )
            modelo_usado = resp_llm.modelo
            sql_crudo = resp_llm.texto

            validacion: ResultadoValidacion = validar_sql(
                sql_crudo,
                catalogo=self.catalogo,
                esquema=self.esquema,
                tablas_gold=self.tablas_gold,
                limite_maximo=self.limite_maximo,
            )

            intento = IntentoSQL(
                numero=num_intento,
                sql_crudo=sql_crudo,
                sql_seguro=validacion.sql_seguro,
                errores_validacion=list(validacion.errores),
                latencia_llm_ms=resp_llm.latencia_ms,
            )

            if not validacion.valido or not validacion.sql_seguro:
                intentos.append(intento)
                motivo = "Validación de seguridad rechazada: " + " | ".join(validacion.errores)
                prompt_actual = self._prompt_correccion(pregunta, sql_crudo, motivo)
                continue

            t0 = time.perf_counter()
            try:
                columnas, filas = self.ejecutor_sql(validacion.sql_seguro)
                intento.latencia_sql_ms = int((time.perf_counter() - t0) * 1000)
                intentos.append(intento)

                respuesta_txt = None
                if redactar_respuesta:
                    respuesta_txt = self._redactar_respuesta(
                        pregunta, validacion.sql_seguro, columnas, filas
                    )

                return ResultadoConsultaSQL(
                    pregunta=pregunta,
                    exito=True,
                    sql_final=validacion.sql_seguro,
                    columnas=columnas,
                    filas=filas,
                    respuesta_natural=respuesta_txt,
                    intentos=intentos,
                    modelo=modelo_usado,
                )
            except Exception as exc:  # noqa: BLE001 - capturamos errores reales de Spark SQL
                intento.latencia_sql_ms = int((time.perf_counter() - t0) * 1000)
                intento.error_ejecucion = str(exc)
                intentos.append(intento)
                prompt_actual = self._prompt_correccion(
                    pregunta, validacion.sql_seguro, f"Error de ejecución Spark SQL: {exc}"
                )

        ultimo = intentos[-1]
        error_final = ultimo.error_ejecucion or " | ".join(ultimo.errores_validacion)
        return ResultadoConsultaSQL(
            pregunta=pregunta,
            exito=False,
            sql_final=ultimo.sql_seguro,
            intentos=intentos,
            error_final=error_final,
            modelo=modelo_usado,
        )
