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

## Ejecutar Bronze · reclamos

1. Esperar a que se sincronicen `src/` y `01_bronze_reclamos.py` con Databricks.
2. En **Run and Debug** de VS Code, seleccionar **Bronze: reclamos** y ejecutar. También se puede abrir `01_bronze_reclamos.py` y usar **Run on Databricks → Run File as Workflow**.
3. Revisar el resumen: `estado = OK` y los conteos de entrada y salida deben coincidir.

La ejecución usa el catálogo actual. Para elegir otro, completar `parameters.catalogo` en `.vscode/launch.json` con su nombre exacto. El volumen y el esquema Bronze ya deben existir.

Lee `/Volumes/<catalogo>/bronze/fuentes/reclamos.csv` y reemplaza únicamente la tabla `<catalogo>.bronze.reclamos`. Conserva los ocho campos como texto, incluidos vacíos y duplicados, y agrega fuente, archivo, fecha de ingesta y SHA-256 del original. Repetir la carga conserva los registros de negocio y renueva la fecha de auditoría. No modificar el original durante la ejecución.

## Ejecutar Bronze · inmobiliarias

Abrir `01_bronze_inmobiliarias.py`, esperar la sincronización y usar **Run on Databricks → Run File as Workflow**. También está disponible **Bronze: inmobiliarias** en Run and Debug.

Extrae únicamente `inmobiliarias` desde `crm_properati.sqlite` y reemplaza `<catalogo>.bronze.inmobiliarias`, conservando sus nueve campos, tipos y nulos. Agrega metadatos de ingesta y tabla de origen. El resultado esperado es `OK` con 2.508 filas de entrada y salida; una segunda ejecución debe conservar ese conteo.

[Consigna de E1](https://github.com/CienciadeDatos2026/LabIntegrador/blob/main/entregas/E1-ingenieria-de-datos/README.md) · [Configuración de la extensión](https://docs.databricks.com/aws/en/dev-tools/vscode-ext/configure)
