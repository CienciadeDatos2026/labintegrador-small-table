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

[Consigna de E1](https://github.com/CienciadeDatos2026/LabIntegrador/blob/main/entregas/E1-ingenieria-de-datos/README.md) · [Configuración de la extensión](https://docs.databricks.com/aws/en/dev-tools/vscode-ext/configure)
