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

Abrir `02_silver.py`, esperar la sincronización y usar **Databricks → Run File as Workflow**. Aplica limpieza, tipado y reglas de negocio, enviando anomalías a tablas de cuarentena (`<catalogo>.silver.<tabla>_cuarentena`). Cada fila en cuarentena registra todos los motivos que le aplican.

En **Run and Debug** se puede elegir **Silver: todas** o cualquiera de las fuentes individuales (**Silver: reclamos**, **Silver: inmobiliarias**, **Silver: consultas**).

| Tabla en Silver | Descripción y reglas aplicadas |
| --- | --- |
| `reclamos` | `id_reclamo` como texto y fechas a `DateType`. Conserva el texto para E3 NLP. La fecha de resolución puede estar vacía, pero si está informada y es inválida va a cuarentena. La carga no deduplica y deja disponible una clasificación reutilizable de IDs repetidos como copias exactas o conflictos. |
| `inmobiliarias` | CUIT en formato de 11 dígitos, tarifas `>= 0` y fechas tipadas y validadas. Solo las copias exactas sobrantes van a cuarentena; las filas distintas del mismo ID se conservan como historial. `es_actual = 1` identifica el registro con la fecha de alta más reciente, incluso si tiene fecha de baja. Los CUIT ficticios no se validan por dígito verificador. |
| `consultas` | Unifica ambos sistemas con nombres del esquema reciente en minúscula, conserva el texto original, valida fechas y deduplica copias exactas dentro de cada sistema. Los IDs repetidos con contenido distinto van completos a cuarentena. |

Cada ejecución genera en pantalla un **reporte de calidad** con el conteo de filas de entrada, filas válidas, filas en cuarentena, porcentaje de aceptación y conteo de cada motivo; una misma fila puede contribuir a varios motivos.

Para las reglas y el perfil de duplicados observado en consultas, ver [Silver · consultas](../../docs/silver/consultas.md).
Para el historial y las reglas de inmobiliarias, ver [Silver · inmobiliarias](../../docs/silver/inmobiliarias.md).
El resumen de contratos y controles está en la [guía Silver](../../docs/silver/README.md), con detalle de [reclamos](../../docs/silver/reclamos.md).

## Ejecutar Gold

Gold requiere que las tablas `silver.reclamos`, `silver.inmobiliarias` y `silver.consultas` ya estén creadas y actualizadas. Abrir `03_gold.py`, esperar la sincronización y elegir **Gold: todas** en **Run and Debug**, o usar **Databricks → Run File as Workflow**. Gold lee Silver y publica las dimensiones y hechos en el esquema `gold`; no vuelve a ejecutar Bronze ni Silver.

El resultado debe mostrar `estado=OK`, los conteos de cada dimensión y hecho, y cuántos reclamos o consultas quedaron sin una inmobiliaria relacionada. Las claves surrogate empiezan en 1 y se conservan en ejecuciones posteriores; los miembros nuevos reciben claves mayores a las ya asignadas.

El diseño, los campos, las relaciones y sus límites temporales están en [Modelo Gold](../../docs/gold/modelo_gold.md).
El flujo de capas y el escenario de escalabilidad/costos están en [Arquitectura Medallion](../../docs/arquitectura_medallion.md); la procedencia de cada dimensión y hecho está en [Linaje Gold](../../docs/gold/linaje_gold.md).

## Ejecutar todo E1 en orden

Para reconstruir el pipeline completo desde las fuentes originales, abrir `04_pipeline_completo.py` y elegir **E1: pipeline completo** en **Run and Debug**. También se puede usar **Databricks → Run File as Workflow** sobre ese archivo. Ejecuta Bronze, luego Silver y finalmente Gold, en una sola corrida y con el mismo catálogo. Bronze y las tablas válidas de Silver se reconstruyen; Gold reconstruye los hechos y conserva las claves surrogate existentes. Los archivos fuente no se modifican.

| Parámetro | Valores |
| --- | --- |
| `catalogo` | Nombre del catálogo de trabajo; vacío usa el catálogo actual. |
| `verificar_recarga_bronze` | `no` para la carga normal (predeterminado); `si` para recargar y comparar Bronze antes de continuar. |

La comprobación de recarga duplica el procesamiento de Bronze y no suele hacer falta en una ejecución normal. Si una capa falla, el notebook se marca como fallido y las capas posteriores no se ejecutan. Se muestran resúmenes separados de las tres capas. No ejecutes dos procesos que escriban estas mismas tablas al mismo tiempo. Esta opción complementa las ejecuciones parciales: `01_bronze.py`, `02_silver.py` y `03_gold.py` siguen sirviendo para iterar o volver a ejecutar una capa.

[Decisiones](../../decisiones.md) · [Diccionario Bronze](../../docs/bronze/diccionario_bronce.md) · [Linaje Bronze](../../docs/bronze/linaje_bronze.md) · [Recuperación y controles Bronze](../../docs/bronze/operacion_bronze.md)

[Consigna de E1](https://github.com/CienciadeDatos2026/LabIntegrador/blob/main/entregas/E1-ingenieria-de-datos/README.md) · [Configuración de la extensión](https://docs.databricks.com/aws/en/dev-tools/vscode-ext/configure)
