# Linaje inicial · Bronze

`01_bronze.py` invoca `src/medallion/bronze/pipeline.py`, que selecciona fuentes y llama a cada ingesta. Las lecturas se realizan directamente desde los originales en `/Volumes/<catalogo>/bronze/fuentes/`.

| Origen dentro de fuentes/ | Función / módulo en src/medallion/bronze | Lectura y destino |
| --- | --- | --- |
| reclamos.csv | ingerir_reclamos / reclamos.py | CSV UTF-8, ocho campos String → `<catalogo>.bronze.reclamos`. |
| crm_properati.sqlite · inmobiliarias | ingerir_inmobiliarias / inmobiliarias.py | Copia temporal de SQLite en modo lectura, nueve campos TEXT/INTEGER → `<catalogo>.bronze.inmobiliarias`. |
| consultas/consultas_2025_10.csv hasta consultas_2025_12.csv | ingerir_consultas / consultas.py | CSV Windows-1252, punto y coma, unión de archivos con el mismo esquema → `<catalogo>.bronze.consultas_oct_dic_2025`. |
| consultas/consultas_2026_01.csv hasta consultas_2026_07.csv | ingerir_consultas / consultas.py | CSV UTF-8, `,`, unión de archivos con el mismo esquema → `<catalogo>.bronze.consultas_ene_jul_2026`. |

