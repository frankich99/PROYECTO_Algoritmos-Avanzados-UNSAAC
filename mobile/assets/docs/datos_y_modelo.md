# Datos, unidades y alcance del modelo

Referencia técnica del Grupo 5. Revisado el 14/12/2026 (base `origin/main`
en `8f71bf4`, 144 commits), con revisión editorial del 20/12/2026 en
`ramaFRANKI`. Los datos canónicos siguen fechados el 28/10/2026. Este
documento separa los supuestos del modelo de las mediciones guardadas.

## Tres problemas distintos

| Uso | Fuente de pesos | ¿Pendiente por tramo? | ¿Tráfico por tramo? |
| --- | --- | --- | --- |
| Ejemplo de seis nodos | `python/src/models/cusco_network.py` y `python/src/utils/cost_model.py` | Sí, pero longitudes y pendientes **esquemáticas** | Solo si se pasa explícitamente un factor al modelo |
| Benchmark de colas | `python/src/generators/instance_generator.py` | No; pesos sintéticos | No |
| Consulta OSM canónica | `python/data/processed/cusco_osm_drive.json` | No: el snapshot no contiene elevación ni pendiente | No: usa `travel_time_sec` de flujo nominal |

El snapshot OSM se descargó el **28/10/2026 17:29 UTC**. El archivo JSON
registra 891 nodos y **2,148 tramos crudos** de OSMnx; al cargarlos en el
grafo simple (`osm_loader.py`), se conserva el menor peso por par dirigido
`(u, v)` y quedan **2,139 aristas dirigidas únicas**, con longitudes en
metros y tiempos en segundos. La
conversión usa `travel_time` de OSMnx, o `length_m / speed` con `maxspeed` de
OSM o un valor supuesto según `highway` cuando falta. No equivale a velocidad
medida en tráfico real. El caso canónico elige origen próximo al centro y
destino alcanzable de mayor costo temporal. Su costo base es **387.197 s**,
longitud **2810.6 m** y ruta de **17 vértices**.

La zona puede consultarse visualmente en
<https://www.openstreetmap.org/directions?to=cusco#map=19/-13.517131/-71.978632>.
Ese enlace y la captura incluida en el informe sirven como referencia
geográfica; los resultados no se obtuvieron leyendo la imagen. OSMnx descargó
la red de conducción (`network_type="drive"`) alrededor de
`(-13.5165, -71.9788)` con un radio de 1,500 m y la guardó como
`cusco_osm_drive.json`. El snapshot se usa como entrada congelada para
construir el grafo dirigido y repetir las mediciones sin depender de una
descarga nueva durante cada ejecución.

En la aplicación web, activar clima y/o un horario simulado multiplica **todos**
los pesos temporales por un mismo número mediante `uniformly_scaled`. La
elección de ruta no cambia. La clase de vía es siempre `avenida`: no se
clasifican aristas OSM ni se asignan factores por tramo. La lectura opcional
de TomTom consulta un solo segmento y no interviene en la ruta. No atribuir
cambios de ruta a TomTom ni presentar los factores horarios como aforos.

## Variables de la consulta meteorológica

Fuente del experimento canónico: `python/data/processed/applied_results.json`,
campo `weather_sensitivity.observation`. Es una respuesta de modelo de
Open-Meteo del **28/10/2026**, originalmente guardada a las 17:33:13 UTC
en un snapshot anterior. Su campo `current.time` era
**28/10/2026 12:30, America/Lima (UTC−5)**. Las coordenadas solicitadas son
(-13.5165, -71.9788); el punto de grilla devuelto es (-13.462214, -71.96707).
No se trata de una estación física en Perayoc o Kayra. `cached: true` al
recargar el archivo significa lectura local, no observación en tiempo real.

| Campo | Valor del snapshot | Unidad / procedencia |
| --- | ---: | --- |
| `temperature_c` | 17.0 | °C; respuesta `current.temperature_2m` |
| `precipitation_mm` | 0.1 | mm por intervalo de 900 s; `current.precipitation` |
| `visibility_m` | 8920 | m; `current.visibility` |
| `wind_speed_kmh` | 12.4 | km/h; `current.wind_speed_10m` |
| `wind_gusts_kmh` | 40.7 | km/h; `current.wind_gusts_10m` |
| `weather_code` | 51 | código WMO; descripción: llovizna ligera |
| `relative_humidity_pct` | **No registrada** | El cargador usa **50 % por defecto**; no es medición. El 46 % citado antes no tiene respaldo en este registro. |
| `surface_pressure_hpa` | **No registrada** | El cargador actual usa `None` (sin dato); 687 hPa en borradores anteriores no fue medición. |
| `rain_mm`, `cloud_cover_pct` | **No registrados** | El cargador tiene valores predeterminados; no atribuirlos al proveedor. |

La función `weather_multiplier` de `python/src/services/weather.py` aplica
coeficientes de **escenario**, no calibrados contra tiempos de viaje: lluvia
0.20 sobre referencia de 10 mm; baja visibilidad 0.15 sobre referencia de
10 000 m; ráfagas 0.10 sobre 80 km/h; humedad 0.08 solo si supera 65 %. Con
estos datos, `m = 1.0691`; la humedad predeterminada de 50 % aporta cero al
cálculo. `387.197 × 1.0691 = 413.952312 s`. El factor es uniforme y conserva
la ruta. El resultado es **sensibilidad estimada**, no tiempo de viaje medido.

El modelo horario de `python/src/services/traffic.py` asigna supuestos
`fluido=1.00`, `moderado=1.25`, `alto=1.65` y `hora_punta=2.20` a partir de
hora local; usa sensibilidades hipotéticas por clase de vía. Sin snapshot de
tráfico canónico ni experimento de tráfico en `applied_results.json`, **no hay
resultado numérico reproducible de congestión para citar en el informe**. La
vista de rutas toma la clase constante `avenida` para toda la red. Si se desea
estudiar tráfico diferencial, harán falta clases por arista, fuente validada,
pruebas, semillas o instantánea, tabla y análisis separado; no se incorpora
automáticamente por existir una fórmula.

## Datos y figuras del informe

- `python/data/processed/benchmark_results.json`: muestras originales,
  semillas, entorno, medianas, IQR y operaciones; **1350** ejecuciones medidas.
  Fue generado el 28/10 antes de corregir el certificado. Su etiqueta
  histórica `certificado O(V+E)` omite el costo de leer caminos explícitos;
  se conserva intacta para no alterar retrospectivamente el registro. La
  versión actual de `certificate.py` añade la detección de ciclos falsos.
- `python/data/processed/pilot_benchmark_results.json`: **18** muestras
  guardadas el 04/11/2026. Es un piloto histórico posterior al banco canónico;
  su figura `latex/figuras/piloto_mediciones.png` se incluye en metodología y
  no se usa para decidir el rendimiento de las colas.
- `python/data/processed/delivery_pilot.json`: piloto de revisión de la
  segunda entrega con **120** muestras generadas el 14/12/2026 (disperso
  `V = 30, 100`, denso `V = 30, 60`, 2 instancias y 5 repeticiones por cola;
  replicado en `data/` y `web/public/data/`). Va separado del piloto histórico
  de 18 muestras y no altera el banco canónico de 1,350 ejecuciones.
- `python/data/processed/applied_results.json`: consulta OSM, tres colas,
  extensión A* y **solo** sensibilidad climática; no incluye tráfico.
- `python/data/processed/memory_benchmark_results.json`: perfilado espacial
  separado con `tracemalloc` (semilla `12345`, 3 instancias por escala en las
  10 escalas sintéticas más el snapshot OSM Centro de 891 nodos y 2,139
  aristas dirigidas únicas), replicado en `data/`, `web/public/data/` y
  `mobile/assets/data/`.
  Mide pico de memoria asignada en estructura aislada y núcleo de Dijkstra sin
  alterar `benchmark_results.json`.
- `python/scripts/reproduce_canonical.py`: genera tablas en `latex/tablas/` y
  figuras `benchmark_canonico.png`, `operaciones_canonicas.png` y
  `ruta_osm_cusco.png` en `latex/figuras/`. Las tres se insertan en la sección
  de resultados de `latex/main.tex`.
- `python/scripts/reproduce_memory.py`: regenera
  `memory_benchmark_results.json` (o reutiliza el archivo existente con
  `--plot-only`), sincroniza sus copias publicables y exporta la tabla
  `latex/tablas/memoria_colas.tex` y la figura `latex/figuras/memoria_colas.png`.
- `colab/rutas_minimas_cusco.ipynb`: demostración pedagógica independiente; no
  es fuente de las cifras OSM ni del benchmark canónico.

No sobrescribir los JSON canónicos al comprobar un escenario. Las mediciones
de pared cambian al repetir el benchmark en otra máquina o fecha; el costo
óptimo del snapshot y los parámetros de generación sí deben reproducirse.

## Snapshot local posterior y aplicación web

`python/data/processed/weather_cusco.json` se actualizó después del caso
canónico con una respuesta distinta de **OpenWeatherMap**: consulta del
31/10/2026 a las 23:58:57 UTC, guardada el 01/11 a las 00:00:51 UTC.
Reporta 15.13 °C, 55 % de humedad, 0 mm de precipitación, 10 000 m de
visibilidad y 12.96 km/h de ráfagas. La respuesta original trae `main.pressure`
= 1013 hPa (nivel del mar) y `main.grnd_level` = **651 hPa** (suelo). En la
primera serialización el campo `surface_pressure_hpa` tomó erróneamente 1013;
se corrigió a 651 usando la respuesta original, sin inventar una lectura.
OpenWeatherMap no identifica una estación física de la UNSAAC en esa respuesta.
Este archivo posterior **no** es la fuente del factor 1.0691 del informe.

La antigua aplicación Streamlit (`python/app.py`) y sus pruebas se retiraron el
05/11/2026. La interfaz vigente es la aplicación React descrita en la sección
siguiente; no se mantiene una segunda web ni una traza manual separada.

## Interfaz React, API y cliente móvil (revisión 14/12/2026)

La migración inicial a `web/` y `python/web_api.py` se publicó el 05/11/2026.
La aplicación de `web/` organiza el flujo en ocho vistas (`Rutas`, `Instancias`, `Comparar`, `Experimentos`, `Cobertura Cusco`, `Evidencias`, `Datos y método` y `Acerca de`) y consume `python/web_api.py`, el mismo contrato que usa el cliente Android en Flutter (`mobile/`, Rutas Cusco Pro v1.2.0, con SQLite local y copias offline de evidencias y documentación). Los APK de `apk-mobile/` se compilaron el 14/11/2026; sus assets embebidos reflejan esa fecha hasta recompilar con Flutter.
Reutiliza los solvers y snapshots; no modifica los JSON canónicos. Distingue
costos físicos solo cuando las aristas tienen atributos viales: los grafos
de pesos genéricos muestran «peso», sin inventar distancia ni tiempo. Para
escenarios uniformes resuelve con los pesos base y escala los costos de salida:
redondear antes cada arista podría cambiar la ruta en un empate muy cercano.
En la vista Rutas se puede elegir la observación histórica del informe, el
archivo local posterior o una consulta meteorológica temporal; las fuentes se
nombran y nunca se confunden. La API no guarda consultas en disco, pero la
interfaz permite guardar una lectura en `localStorage` del navegador bajo una
acción explícita. Se rotula como escenario guardado, no como lectura en vivo.
La consulta actual de ruta reutiliza la lectura obtenida previamente para el
origen; el servidor comprueba el punto y señala que la lectura reenviada por
el navegador no fue verificada por él. Las claves solo se guardan localmente
si se activa «Recordar claves», y no se incluyen en el JSON del resultado.
La temperatura se muestra, pero no contribuye al factor uniforme de costos.

Solo una parte de las aristas de los snapshots contiene geometría vial; la API
devuelve la polilínea completa cuando todos los tramos de la ruta la tienen y,
si falta alguno, dibuja segmentos entre nodos y lo advierte. El 05/11/2026 se
publicó `cusco_urbano_drive.json` como cobertura **independiente**: consulta
radial de 3 km recortada por distancia de red, base OSM del 10/08/2026 y 1,938
nodos. El JSON contiene **4,798 tramos crudos** de OSMnx; tras deduplicar
pares dirigidos `(u, v)` conservando el menor peso en el grafo simple, quedan
**4,753 aristas dirigidas únicas**, con `coverage_reviewed: true`. No cubre
todo Cusco ni reemplaza una delimitación administrativa. `python/scripts/build_urban_snapshot.py`
genera primero un pendiente, comprueba límites, distancia al centro,
conectividad y rutas de muestra, y solo publica tras una segunda revisión.
Instrucciones: [`README.md`](../README.md).
