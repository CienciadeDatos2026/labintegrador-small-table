# Entrega 1 · Databricks

## Configuración de cada integrante

Requisitos: Git, VS Code, la extensión Python de Microsoft y acceso al repositorio y al workspace compartido de Databricks.

1. Clonar el repositorio y abrirlo en VS Code:

   ```sh
   git clone https://github.com/CienciadeDatos2026/labintegrador-small-table.git
   cd labintegrador-small-table
   code .
   ```

2. Instalar la extensión oficial **Databricks**.
3. En su panel, configurar la conexión al workspace del equipo con **OAuth** y el usuario propio. Si aparece **Create configuration**, seguir el asistente. La URL del workspace contiene solo `https://` y el dominio.
4. Seleccionar **Serverless → v5**.
5. Ejecutar **Set up Python environment → Full environment setup** y aceptar el entorno `.venv` cuando VS Code lo solicite.
6. En **Remote Folder**, iniciar la sincronización y esperar **WATCHING_FOR_CHANGES**.

Si Connect continúa deshabilitado después de instalarse, seleccionar `.venv` con **Python: Select Interpreter** y ejecutar **Developer: Reload Window** (`Ctrl + Shift + P`).

## Trabajo diario

1. Recibir cambios con `git pull` en la rama `master`, resolviendo primero cualquier cambio local pendiente.
2. Editar en VS Code y mantener activa la sincronización hacia Databricks.
3. Ejecutar en Databricks y revisar resultados.
4. Revisar los cambios y hacer commit y push desde VS Code.

Cada integrante usa su propio usuario y carpeta remota. El código se edita localmente: la sincronización no trae cambios del navegador ni publica en GitHub. Los datos y tablas permanecen en Databricks. Coordinar las ejecuciones que escriban sobre las mismas tablas.

## Ejecutar Bronze

Abrir `01_bronze.py`, esperar la sincronización y usar **Databricks → Run File as Workflow**. Por defecto ejecuta las tres fuentes en el catálogo actual. El notebook llama a `src/medallion/bronze/pipeline.py`, que coordina los módulos por fuente y sus controles. Los módulos de `src/` no se ejecutan por separado.

En **Run and Debug** también se puede elegir **Bronze: todas**, una fuente individual o **Bronze: comprobar recarga**. Esta última ejecuta cada fuente dos veces y compara exactamente sus registros de negocio.

| Parámetro | Valores |
| --- | --- |
| catalogo | Nombre exacto, vacío usa el catálogo actual. |
| fuente | todas, reclamos, inmobiliarias o consultas. |
| verificar_idempotencia | no (carga normal) o si (doble carga y comparación). |

Los parámetros se configuran en `.vscode/launch.json`. El resumen debe indicar `estado=OK` y conteos de entrada/salida iguales. En la comprobación de recarga también debe indicar `idempotencia=OK`.

| Tabla en Bronze | Registros del paquete |
| --- | ---: |
| reclamos | 5.285 |
| inmobiliarias | 2.508 |
| consultas_oct_dic_2025 | 153.198 |
| consultas_ene_jul_2026 | 785.525 |

Se conservan los campos de negocio y duplicados. Se lee directamente de `/Volumes/<catalogo>/bronze/fuentes/` y cada carga reconstruye solo las tablas de su selección. No editar originales ni ejecutar escritores simultáneos sobre las mismas tablas.

## Ejecutar Silver

Abrir `02_silver.py`, esperar la sincronización y usar **Databricks → Run File as Workflow**. Aplica limpieza, tipado, deduplicación y reglas de negocio, enviando anomalías a tablas de cuarentena (`<catalogo>.silver.<tabla>_cuarentena`).

En **Run and Debug** se puede elegir **Silver: todas** o cualquiera de las fuentes individuales (**Silver: reclamos**, **Silver: inmobiliarias**, **Silver: consultas**).

| Tabla en Silver | Descripción y reglas aplicadas |
| --- | --- |
| `reclamos` | Deduplicada por `id_reclamo`, tipado a entero y fechas a `DateType`, preservación del texto libre para E3 NLP. |
| `inmobiliarias` | CUIT normalizado a dígitos numéricos, tarifas `>= 0`, fechas tipadas a `DateType` y deduplicada por `id_inmobiliaria`. |
| `consultas` | **Unificación** de oct-2025/dic-2025 y ene-2026/jul-2026 bajo un esquema único armonizado, tipado de fechas a Timestamp/Date y deduplicación. |

Cada ejecución genera en pantalla un **reporte de calidad** con el conteo de filas de entrada, filas válidas, filas en cuarentena, porcentaje de aceptación y desglose de motivos de descarte.

[Decisiones](../../decisiones.md) · [Diccionario](../../docs/diccionario_bronce.md) · [Linaje](../../docs/linaje_bronze.md) · [Recuperación y controles](../../docs/operacion_bronze.md)

[Consigna de E1](https://github.com/CienciadeDatos2026/LabIntegrador/blob/main/entregas/E1-ingenieria-de-datos/README.md) · [Configuración de la extensión](https://docs.databricks.com/aws/en/dev-tools/vscode-ext/configure)
