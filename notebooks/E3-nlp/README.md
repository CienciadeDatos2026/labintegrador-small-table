# E3 · Texto de reclamos y riesgo de baja

Queríamos saber si entender **qué dicen los reclamos** ayuda a Cuentas y Retención a decidir a qué inmobiliarias llamar primero. En E2 ya teníamos variables sobre el volumen y la recencia de los reclamos. En E3 agregamos su contenido y medimos si mejora la lista diaria de diez cuentas.

Trabajamos con una fila por **inmobiliaria y fecha de corte**. Usamos reclamos de los **90 días hasta el corte**, incluido ese día, y buscamos anticipar bajas en los **30 días siguientes**.

## 01 · Adquisición y limpieza

Elegimos el texto libre de los reclamos de Soporte porque ahí las inmobiliarias cuentan qué problemas tienen con el portal y a veces explican por qué están pensando en cancelar. Leímos la columna `texto` de `silver.reclamos` junto con el identificador del reclamo, la inmobiliaria y la fecha. Silver conserva el contenido del CSV y ya trae las fechas tipadas.

En [00_adquisicion_limpieza](00_adquisicion_limpieza.py) revisamos el esquema, las fechas, los textos vacíos y los caracteres que podían indicar problemas de codificación. Después aplicamos **Unicode NFC** a una copia del texto para unificar las distintas formas de representar una letra con tilde. Usamos expresiones regulares para enmascarar correos, teléfonos, enlaces y posibles nombres. Guardamos una versión enmascarada para mostrar ejemplos y otra para el modelo, en minúsculas, sin tildes ni marcadores y con espacios uniformes.

La corrida leyó **5.285 reclamos de 1.931 inmobiliarias**, del **10 de abril de 2025 al 30 de julio de 2026**. Todos conservaron texto utilizable y quedaron **1.240 textos normalizados distintos**. No aparecieron los indicadores de mala codificación que revisamos. La regla de nombres enmascaró coincidencias en **381 filas** y los controles residuales dieron cero para los patrones evaluados. Al cotejar una muestra con el CSV, vimos que «Hola, las consultas son de curiosos» quedó como «Hola, `[NOMBRE]` de curiosos». Ese caso confirmó que la regla puede ocultar palabras comunes y quitar información útil.

## 02 · Preprocesamiento y exploración

En [01_preprocesamiento_representaciones](01_preprocesamiento_representaciones.py) reconstruimos el panel de E2 y juntamos los reclamos que ya estaban disponibles para cada cuenta al momento del corte. Dentro de cada ventana usamos una copia de cada texto normalizado idéntico para que una plantilla repetida no domine la representación. Conservamos las cuentas sin texto y mantuvimos en E2 los conteos de reclamos. Antes de explorar separamos entrenamiento y validación.

En entrenamiento revisamos la cobertura y longitud del texto, las palabras frecuentes por grupo y cómo cambian los temas según el mes de corte. En la sección 6.2 buscamos también las 15 expresiones de dos palabras más frecuentes por grupo. Contamos cada par dentro de un reclamo y solo una vez por inmobiliaria y corte, aunque se repita en esa ventana. Conservamos palabras como «no» y «sin». El porcentaje se calcula sobre todas las filas del grupo, incluidas las que no tienen texto.

Los extractos enmascarados nos ayudaron a interpretar tres observaciones:

| Observación | Ejemplo de la corrida |
| --- | --- |
| El texto estuvo disponible en el **97,4 %** de las filas con baja y en el **32,7 %** de las filas sin baja. La longitud media fue de **236,9** y **26,7** caracteres, respectivamente, contando las ventanas vacías como cero. | Una ventana con baja combinaba un reclamo por caída del CRM y otro por un doble débito. |
| La expresión «sin respuesta» apareció en **983 de 6.512 filas con baja (15,10 %)** y en **1.451 de 243.848 filas sin baja (0,60 %)**. Aunque el conteo bruto es mayor en el grupo sin baja, la expresión es proporcionalmente más frecuente en el grupo con baja. | Un reclamo decía «Llevamos una semana sin respuesta del soporte». La muestra incluye esa expresión en ventanas de ambos grupos. |
| Los mensajes contienen variantes y errores de tipeo que separan palabras que expresan lo mismo. | En una ventana apareció «perdimos conslutas». La limpieza de mayúsculas y tildes conserva esa errata, por lo que el tokenizador la trata como un término distinto de «consultas». |

Reconstruimos el conteo de «sin respuesta» con el CSV de reclamos, el CRM y los mismos cortes de entrenamiento. Coincidieron los totales de filas y de filas con texto de la corrida de Databricks. Las ventanas diarias se solapan y una misma cuenta puede aparecer en varios cortes. Estas observaciones describen los datos de entrenamiento. La comparación de modelos mide si el contenido del texto aporta información adicional al conteo y a las otras variables de E2.

## 03 · Representaciones de texto

| Representación | Cómo la construimos |
| --- | --- |
| **Reglas** | Buscamos expresiones de cinco temas: intención de baja, facturación o tarifas, consultas, demoras de Soporte y urgencia. Cada indicador vale `1` si encuentra una coincidencia en la ventana y `0` en los demás casos. Por ejemplo, «dar de baja» activa el primer indicador y «sin respuesta» activa el de demoras. |
| **TF-IDF** | Separamos el texto en palabras, quitamos palabras comunes y aprendimos un vocabulario de hasta 1.000 términos. El peso de cada término combina cuántas veces aparece en la ventana y qué tan extendido está entre las ventanas de entrenamiento. Ajustamos el vocabulario y los pesos solo con entrenamiento y los reutilizamos en validación. |

Probamos las representaciones por separado. Cada variante suma sus propias variables a las siete variables tabulares de E2.

## 04 · Cuánto mejoró el modelo

En [02_riesgo_baja_nlp](02_riesgo_baja_nlp.py) entrenamos tres versiones del **Random Forest**, el modelo elegido en E2, con la misma configuración de árboles. Usamos la misma partición temporal de la [corrida de E2](../E2-features-modelos/experimentos.md): **250.360 filas** de entrenamiento hasta el **2 de mayo de 2026**, un embargo de 30 días y **58.370 filas** de validación del **2 de junio al 1 de julio de 2026**. Hubo **798 observaciones positivas** en validación. Una misma baja puede etiquetar como positivas varias filas de la misma cuenta en días distintos.

El **precision@10** mide qué proporción de las diez cuentas priorizadas registró una baja dentro del plazo. El **recall@10** mide qué proporción de las bajas de cada corte quedó en esas diez posiciones. Reportamos el promedio de los cortes diarios.

| Modelo | Precision@10 | Cambio vs. E2 | Recall@10 | Cambio vs. E2 | Tiempo reportado |
| --- | ---: | ---: | ---: | ---: | ---: |
| Random Forest de E2, sin texto | 68,00 % | — | 25,32 % | — | 19,7 s |
| Random Forest + reglas | **72,00 %** | **+4,00 pp** | **26,63 %** | **+1,31 pp** | 22,2 s |
| Random Forest + TF-IDF | 70,67 % | +2,67 pp | 26,50 % | +1,18 pp | 29,4 s |

Las dos representaciones mejoraron frente a E2 en esta corrida. Con las reglas pasamos de **6,8 a 7,2 aciertos por cada diez cuentas priorizadas**, o **12 aciertos adicionales** sumando los 30 cortes. Elegimos las reglas para el análisis de casos porque tuvieron el mayor recall y su señal temática es fácil de revisar. La diferencia con TF-IDF fue pequeña y se midió sobre un único período de validación.

## 05 · Cuándo ayudó el texto y cuándo generó falsas alarmas

Comparamos los puestos de E2 y los del modelo con reglas en cada corte. Revisamos las cinco bajas promovidas y las cuatro falsas alarmas nuevas **mostradas por el notebook**. Parafraseamos los reclamos que ya estaban disponibles en cada corte y contrastamos la fecha de baja con el CRM.

| Corte | Cuenta | Puesto E2 → reglas | Qué vimos |
| --- | --- | ---: | --- |
| 18/06 | `INM-02005` | 15 → 3 | Reportó facturación incorrecta por segunda vez y planteó cancelar si no le respondían. La baja se registró **30 días** después. |
| 03/06 | `INM-02021` | 11 → 7 | Había anunciado que daría de baja el servicio. Tenía **cero reclamos en los 30 días previos**, pero el mensaje entró en la ventana de 90 días. La baja llegó **23 días** después del corte. |
| 04/06 | `INM-00673` | 16 → 8 | Cuestionó la calidad de las consultas y dijo que evaluaba dejar el portal. Se dio de baja **al día siguiente**. |
| 11/06 | `INM-02324` | 20 → 8 | Había cuestionado el aumento y el precio del servicio. Se dio de baja **9 días** después. |
| 18/06 | `INM-02445` | 13 → 8 | Cuestionó la relación entre el precio y lo que recibía y reportó un doble débito. Se dio de baja **30 días** después. |

| Corte | Cuenta | Puesto E2 → reglas | Por qué fue una falsa alarma en ese corte |
| --- | --- | ---: | --- |
| 03/06 | `INM-02445` | 16 → 6 | Ya había cuestionado el precio, pero su baja quedó a **45 días** del corte. |
| 14/06 | `INM-00713` | 11 → 6 | Habló del aumento, las consultas duplicadas y la falta de ventas. La baja quedó a **34 días**. |
| 11/06 | `INM-02005` | 18 → 7 | Ya había amenazado con cancelar por facturación, pero la baja quedó a **37 días**. |
| 26/06 | `INM-02093` | 22 → 10 | Mencionó problemas de facturación, falta de ventas y demoras de Soporte. La baja quedó a **32 días**. |

En estos cuatro casos, el texto apuntaba a un problema de retención y el ranking se adelantó al horizonte de evaluación. `INM-02005` lo ilustra bien: la misma baja quedó fuera de los 30 días el 11 de junio y dentro del plazo el 18. Las expresiones y los cambios de puesto ayudan a interpretar qué información tenía el modelo en cada corte. Para atribuir el cambio a una frase concreta haría falta un análisis adicional.

## Cómo reproducir la corrida

1. Abrir [02_riesgo_baja_nlp](02_riesgo_baja_nlp.py) en Databricks, con los tres notebooks en la misma carpeta y el código de E2 disponible en el repositorio.
2. Elegir en `e3_catalogo` el catálogo con las tablas Silver de E1, o dejarlo vacío si ya es el catálogo activo. Para reproducir esta corrida, mantener el fin de observación en **2026-07-31**, **30 días** de validación, horizonte de **30 días**, ventana de texto de **90 días** y un límite diario de **10 cuentas**.
3. Ejecutar **Run all**. El notebook llama a `01_preprocesamiento_representaciones`, que carga `00_adquisicion_limpieza`. Las secciones 7, 8 y 9 muestran la comparación, los casos y el resumen de la corrida.
