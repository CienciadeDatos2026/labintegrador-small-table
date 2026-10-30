# Operación y recuperación de Bronze

## Fuentes

El paquete es una exportación estática del laboratorio. Los originales se conservan en `data/raw/` de la computadora y en `/Volumes/<catalogo>/bronze/fuentes/`. La ingesta lee directamente de ese volumen, no genera copias versionadas ni requiere manifiestos de hashes.

No editar los originales durante el laboratorio. El código no los modifica. Si falta o se daña un archivo del volumen, volver a subir el mismo archivo del paquete conservado localmente. Si se recibe otro paquete, revisar sus columnas y formatos antes de adaptar la ingesta.

La copia temporal del SQLite se mantiene únicamente para poder abrirlo con `sqlite3` en el driver y se elimina al terminar la lectura. No es un respaldo ni un mecanismo de versionado.

## Ejecución

`01_bronze.py` admite `catalogo` (vacío usa el actual), `fuente` (`todas`, `reclamos`, `inmobiliarias`, `consultas`) y `verificar_idempotencia` (`si`/`no`). Los valores por defecto permiten ejecutar todas las fuentes con una carga normal desde VS Code.

Se verifican archivos presentes y no vacíos, cabeceras/esquemas, estructura de registros y conteos entre origen, Spark y Delta. No se eliminan duplicados ni se imputan faltantes. Se conserva el hash de cada archivo como metadato informativo, sin un valor obligatorio contra el que compararlo.

Con `verificar_idempotencia=si` se carga cada fuente dos veces y se compara exactamente el multiconjunto de registros de negocio mediante EXCEPT ALL en ambos sentidos. Esto detecta cambios en valores y duplicados, aunque el número de filas coincida. Se excluyen los metadatos técnicos, que pueden cambiar. Los originales deben permanecer iguales durante las dos cargas.

## Fallos y recuperación

- Archivo ausente o dañado: volver a cargar el original exacto y repetir la fuente.
- Error de formato o esquema: revisar la fuente y las reglas del lector. No omitir registros para forzar una ejecución exitosa.
- Error de permisos: revisar el Task run y los accesos al volumen/esquema.
- Diferencia de conteos antes de escribir: la ingesta afectada se detiene antes de reemplazar su tabla.
- Error posterior a la escritura: revisar el resultado y repetir desde los originales, la tabla puede haber sido actualizada.
- Fallo de la comprobación de recarga: revisar los lectores y resolver la diferencia antes de consumir Bronze.

Las tablas se escriben por separado, sin una transacción conjunta. Un fallo no revierte las tablas anteriores. Después de resolverlo, volver a ejecutar la selección afectada, antes de consumir el conjunto desde Silver, completar una ejecución exitosa de todas las fuentes. Coordinar las ejecuciones para evitar escritores simultáneos.

Las recargas usan `overwrite` para reconstruir las tablas desde el paquete original. No es necesario borrar tablas ni volver a ejecutar la preparación del entorno. El historial de Delta permite revisar versiones recientes, pero la recuperación de esta entrega se apoya en conservar los archivos originales.

Si quedaron carpetas de copias de una ejecución anterior, esta versión ya no las utiliza ni las elimina automáticamente.
