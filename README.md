# Rutas Mínimas con Colas de Prioridad en Redes Viales Urbanas del Cusco

[![Python 3.12](https://img.shields.io/badge/Python-3.12%2B-blue.svg?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI v1.5.0](https://img.shields.io/badge/FastAPI-v1.5.0-009688.svg?logo=fastapi&logoColor=white)](https://rutas-cusco-unsaac.onrender.com/docs)
[![React 19](https://img.shields.io/badge/React-19%20%7C%20TypeScript-61DAFB.svg?logo=react&logoColor=black)](https://frankich99.github.io/PROYECTO_Algoritmos-Avanzados-UNSAAC/)
[![Flutter 3.47](https://img.shields.io/badge/Flutter-3.47%20%7C%20Dart-02569B.svg?logo=flutter&logoColor=white)](mobile/)
[![Android APK](https://img.shields.io/badge/Android%20APK-v1.2.0-3DDC84.svg?logo=android&logoColor=white)](apk-mobile/)
[![Tests Multiplataforma](https://img.shields.io/badge/Tests-464%20passed%20(380%20Py%20%7C%2044%20Web%20%7C%2040%20Móvil)-brightgreen.svg)](python/tests/)
[![Informe Académico](https://img.shields.io/badge/Informe-LaTeX%20(75%20p%C3%A1gs.%2C%203.58%20MB)-orange.svg?logo=latex&logoColor=white)](latex/main.pdf)
[![Red OSM Cusco](https://img.shields.io/badge/OSM%20Cusco-891%20nodos%20%7C%202139%20aristas-informational.svg)](python/data/processed/cusco_osm_drive.json)

**Universidad Nacional de San Antonio Abad del Cusco (UNSAAC)**  
Facultad de Ingeniería Eléctrica, Electrónica, Informática y Mecánica · Escuela Profesional de Ingeniería Informática y de Sistemas  
**Asignatura:** Algoritmos Avanzados (2026-II) · **Docente:** Ing. Héctor Eduardo Ugarte Rojas · **Equipo:** Grupo 5

---

## Enlaces en Producción

* **Aplicación Web (GitHub Pages):** [frankich99.github.io/PROYECTO_Algoritmos-Avanzados-UNSAAC](https://frankich99.github.io/PROYECTO_Algoritmos-Avanzados-UNSAAC/)
* **API REST (Render):** [rutas-cusco-unsaac.onrender.com](https://rutas-cusco-unsaac.onrender.com) · **Swagger:** [/docs](https://rutas-cusco-unsaac.onrender.com/docs)
* **APK Android (Rutas Cusco Pro v1.2.0):** carpeta [`apk-mobile/`](apk-mobile/) (compilado el `14/11/2026`)
* **Informe Académico (PDF):** [`latex/main.pdf`](latex/main.pdf) (75 páginas, 3.58 MB)
* **Presentación de 10 minutos:** [`PRESENTACION_10MIN/Presentacion_10min_Grupo5_Rutas_Cusco.pdf`](PRESENTACION_10MIN/Presentacion_10min_Grupo5_Rutas_Cusco.pdf) y [guion hablado](PRESENTACION_10MIN/Guion_10min_Grupo5.pdf)
* **Presentación completa de 25 minutos:** [`PRESENTACION_EXPOSICION/Presentacion_Grupo5_Rutas_Cusco.pdf`](PRESENTACION_EXPOSICION/Presentacion_Grupo5_Rutas_Cusco.pdf) y [guion de defensa](PRESENTACION_EXPOSICION/Guion_Exposicion_25min_Grupo5.pdf)
* **Cuaderno Didáctico (Colab):** [`colab/rutas_minimas_cusco.ipynb`](colab/rutas_minimas_cusco.ipynb) (58 celdas, 10 comprobaciones)

---

## Equipo (Grupo 5) y Ramas Git

| Rama | Integrante | Código | Aportes principales y archivos clave |
| :--- | :--- | :---: | :--- |
| **`ramaFRANKI`** | **Noe Franklin Choquenaira Quispe** | `133962` | Arquitectura fullstack ([`web_api.py`](python/web_api.py) `v1.5.0`, [`web/`](web/), [`mobile/`](mobile/) **Rutas Cusco Pro v1.2.0** con SQLite), [`dijkstra.py`](python/src/algorithms/dijkstra.py), [`a_star.py`](python/src/algorithms/a_star.py), [`indexed_min_heap.py`](python/src/datastructures/indexed_min_heap.py), [`osm_loader.py`](python/src/io/osm_loader.py), pruebas ([`test_web_api.py`](python/tests/test_web_api.py), [`test_web_api_perf.py`](python/tests/test_web_api_perf.py), [`test_a_star.py`](python/tests/test_a_star.py), [`mobile/test/`](mobile/test/)) y [`05b_modelo_computacional.tex`](latex/capitulos/05b_modelo_computacional.tex). |
| **`ramaAldo`** | **Aldo Yaranga Achahui** | `103179` | Suite AAA ([`test_cli.py`](python/tests/test_cli.py), [`test_validation_io.py`](python/tests/test_validation_io.py), [`test_equivalence.py`](python/tests/test_equivalence.py), [`test_model_validation.py`](python/tests/test_model_validation.py), [`web/tests/`](web/tests/)), CLI ([`cli.py`](python/src/cli.py)), [`graph_io.py`](python/src/io/graph_io.py), exportador Graphviz ([`generate_figures.py`](python/src/visualization/generate_figures.py)), certificado $O(\vert V\vert+\vert E\vert)$ ([`certificate.py`](python/src/verification/certificate.py)), [`instancias_pruebas/`](instancias_pruebas/) y [`rutas_minimas_cusco.ipynb`](colab/rutas_minimas_cusco.ipynb). |
| **`ramaYeni`** | **Yeni Ruth Porroa Sivana** | `120893` | Montículo 4-ario indexado ([`d_ary_heap.py`](python/src/datastructures/d_ary_heap.py)), pruebas especializadas de aridad ([`test_dary_specialized.py`](python/tests/test_dary_specialized.py)), tabla de complejidad web ([`ComplexityTable.tsx`](web/src/ComplexityTable.tsx)) y capítulos de fundamentos, stack y diseño ([`03`](latex/capitulos/03_fundamentos_aprendizaje.tex), [`04`](latex/capitulos/04_evaluacion_stack.tex), [`06`](latex/capitulos/06_diseno_algoritmico.tex)). |
| **`RamaRomario`** | **Romario Quispe Rimachi** | `164257` | Montículo de Fibonacci indexado ([`fibonacci_heap.py`](python/src/datastructures/fibonacci_heap.py)), impedancia vial ([`cost_model.py`](python/src/utils/cost_model.py)), clima/tráfico ([`weather.py`](python/src/services/weather.py), [`traffic.py`](python/src/services/traffic.py)), benchmarks temporal y espacial ([`scalability_benchmark.py`](python/src/benchmarks/scalability_benchmark.py), [`memory_benchmark.py`](python/src/benchmarks/memory_benchmark.py)) y pruebas ([`test_memory_benchmark.py`](python/tests/test_memory_benchmark.py), [`test_benchmark_protocol.py`](python/tests/test_benchmark_protocol.py)). |

Estado publicado en `origin/main`: commit `8f71bf4` (**144 commits**, `14/12/2026`). Las cuatro ramas ya están integradas (`d096164` `ramaFRANKI`, `2ebc268` PR #2 `RamaRomario`, `04cde33` PR #3 `ramaAldo` y `baea7e1` PR #4 `ramaYeni`), seguidas de `8c3af8c` (compilación del PDF y assets) y `8f71bf4` (evidencias base). Hay una actualización editorial en curso en `ramaFRANKI` (`20/12/2026`).

---

## Modelo Matemático y Alcance de Datos

El proyecto separa tres ámbitos para no mezclar supuestos con mediciones (detalle en [`docs/DATOS_Y_MODELO.md`](docs/DATOS_Y_MODELO.md)):

1. **Instancia ilustrativa de Cusco (6 nodos) e `instancias_pruebas/`:** usa el modelo de impedancia con pendiente topográfica $\theta(u,v)$ y jerarquía vial (avenida 35 km/h, calle centro 15 km/h, peatonal 8 km/h):
   $$w(u, v) = \frac{L(u, v)}{v_{\text{nom}}(u, v)} \cdot \bigl(1 + 2.5 \cdot \max(0, \theta(u, v))\bigr) \cdot \Omega_{\text{clima}} \cdot \Omega_{\text{tráfico}}$$
2. **Snapshots reales OpenStreetMap de Cusco:**
   * **Centro Histórico (radio ~1.5 km):** `891` nodos, `2,139` aristas dirigidas únicas (`python/data/processed/cusco_osm_drive.json`).
   * **Centro Ampliado (radio ~3 km):** `1,938` nodos, `4,753` aristas dirigidas únicas (cobertura parcial revisada; no abarca toda la ciudad).
   * **Tramos crudos vs. grafo simple:** los JSON guardan `2,148` y `4,798` registros crudos de OSMnx; al cargarlos en grafo simple (`osm_loader.py`), se conserva el menor peso por par dirigido `(u, v)`, quedando `2,139` y `4,753` aristas únicas.
   * Usan `travel_time_sec` de OSM (`length_m / maxspeed`); **no incluyen pendiente por arista ni congestión histórica por tramo**.
3. **Condiciones dinámicas (clima/tráfico):** la observación histórica Open-Meteo del informe aplica un factor uniforme $\Omega_{\text{clima}} = 1.0691$ (`387.197 s` $\to$ `413.952 s`, $+6.91\%$). Al ser uniforme, escala el tiempo pero **no altera la ruta óptima**.

---

## Benchmark Canónico y $A^*$

Banco canónico de **1,350 mediciones** (10 escalas $\times$ 3 instancias $\times$ 15 repeticiones, semilla `12345`) y consulta sobre OSM Centro (`891` nodos, `2,139` aristas):

| Cola de Prioridad | Complejidad Teórica | Sintético Disperso ($E=4V$) | Sintético Denso ($8\%$) | Consulta OSM Cusco (mediana) |
| :--- | :---: | :---: | :---: | :---: |
| **Binary Heap Indexado** | $O((V+E)\log V)$ | Gana 2/5 escalas | Gana 1/5 escalas | **15.65 ms (opción por defecto)** |
| **4-ary Heap Indexado ($d=4$)** | $O((V+E)\log_4 V)$ | **Gana 3/5** (razón 0.964) | **Gana 4/5** (razón 0.954) | 19.87 ms (+26.9 %) |
| **Fibonacci Heap** | $O(E + V\log V)$ amort. | 1.12–1.59× más lento | 1.05–1.44× más lento | 26.09 ms (+66.6 %, 1.666×) |

* **Sin vencedor único:** los rangos IQR de Binary y 4-ary se solapan en las 10 escalas sintéticas; en Python puro, las constantes del Fibonacci superan su ventaja asintótica.
* **$A^*$ consistente:** reduce expansiones de `887` a `823` (`-7.2 %`) en OSM y de `6` a `5` (`-16.7 %`) en la red manual, preservando el costo óptimo (`387.197 s` y `165.33 s`).
* **Perfil espacial (`tracemalloc`):** Binary Heap `132.6 B/vértice` (`1.00×`), 4-ary Heap `134.8 B/vértice` (`1.02×`) y Fibonacci Heap `153.7 B/vértice` (`1.15×`; hasta `1,531.3 KiB` vs `1,177.0 KiB` en el solver con `|V|=5,000`). Reproducible desde la raíz con `.\.venv\Scripts\python.exe python/scripts/reproduce_memory.py`.
* **Verificación:** distancias contrastadas contra Bellman-Ford, NetworkX y certificado propio en $O(|V|+|E|)$.

---

## Aplicación Móvil Android: Rutas Cusco Pro (v1.2.0)

<p align="center">
  <img src="mobile/assets/icon/app_icon.png" width="96" height="96" alt="Rutas Cusco Pro Logo" />
</p>

Cliente **Flutter 3.47 / Dart 3.13** (`mobile/`) conectado al backend FastAPI (Render por defecto; en emulador `http://10.0.2.2:8000`; en red local `http://IP_PC:8000`) con persistencia local en SQLite (`rutas_cusco_local.db`: tablas `saved_instances`, `saved_routes`, `saved_experiments`), sin base de datos externa. Permite consultar rutas en mapa OSM o plano sin conexión, comparar las 4 variantes algorítmicas, editar o importar grafos (JSON/CSV/TXT) y revisar el banco canónico y el informe PDF sin conexión.

### Descarga e Instalación del APK

Los binarios de `apk-mobile/` se compilaron el `14/11/2026`. Los assets embebidos dentro de esos APK reflejan esa fecha hasta recompilar con Flutter (`cd mobile; flutter build apk`).

| Archivo APK | Tamaño | Arquitectura | SHA-256 |
| :--- | :---: | :---: | :--- |
| [`apk-mobile/rutas_cusco_pro_v1.2_arm64.apk`](apk-mobile/rutas_cusco_pro_v1.2_arm64.apk) *(Recomendado)* | 22.87 MB | `arm64-v8a` | `2BE22FDCFFAEBD18603BEDA84D8F7DA45912AD2FCF0854879FD1990C718BF457` |
| [`apk-mobile/rutas_cusco_pro_v1.2_universal.apk`](apk-mobile/rutas_cusco_pro_v1.2_universal.apk) | 59.72 MB | Universal | `6BD63F2D7CAE9F8A3350ECE269AD272B6975535990C762806D82DB839A257B04` |

1. Copia o descarga `rutas_cusco_pro_v1.2_arm64.apk` en tu teléfono Android.
2. Ábrelo desde el gestor de archivos y habilita **Permitir desde esta fuente / Instalar aplicaciones desconocidas** si Android lo solicita.
3. Pulsa **Instalar** y abre **Rutas Cusco Pro**.

---

## Instalación, Ejecución y CLI

### Inicio rápido local (Windows)
```powershell
.\iniciar_local.bat
```
Detecta un puerto libre (`8000`, `8001`, …), levanta FastAPI y abre Vite apuntando automáticamente a ese backend.

### Ejecución manual por componente
```powershell
# 1. Backend FastAPI
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r python/requirements.txt
python -m uvicorn web_api:app --app-dir python --host 127.0.0.1 --port 8000 --reload

# 2. Cliente Web (http://127.0.0.1:5173/)
cd web; npm install; npm run dev

# 3. Cliente Móvil Flutter
cd mobile; flutter pub get; flutter run

# 4. Compilar Informe LaTeX (genera latex/main.pdf)
cd latex; .\compilar.ps1
```

### Comandos CLI y Reproducción (desde `python/`)
```powershell
cd python
..\.venv\Scripts\python.exe main.py list
..\.venv\Scripts\python.exe main.py compare --metric time
..\.venv\Scripts\python.exe main.py astar --target E
..\.venv\Scripts\python.exe main.py run -i ..\instancias_pruebas\json\01_simple_clrs.json -s A -t F
..\.venv\Scripts\python.exe main.py run -i data/instances/clrs_24_6.txt --trace
..\.venv\Scripts\python.exe main.py graphviz --target E
```
* **Instancias didácticas:** 9 archivos listos para Web o CLI en [`instancias_pruebas/`](instancias_pruebas/) (`json/`, `csv_txt/`, `nodos_aristas/`).
* **Reproducir tablas/figuras sin sobrescribir mediciones históricas (desde `python/`):**
  `..\.venv\Scripts\python.exe scripts/reproduce_canonical.py --skip-benchmark --skip-applied`
* **Reproducir perfil espacial `tracemalloc` (desde `python/`):**
  `..\.venv\Scripts\python.exe scripts/reproduce_memory.py` (con `--plot-only` regenera solo tabla y figura).

### Demostración rápida extremo a extremo (Avance 11: 5 pasos)

Desde `python/` en PowerShell (sin encadenamiento `&&`):

```powershell
cd python
# 1. Generar una instancia dirigida reproducible por semilla
..\.venv\Scripts\python.exe main.py generate --type random --nodes 40 --seed 3 -o results/demo_grafo.json
# 2. Validar formato, no negatividad y finitud de pesos (devuelve código 2 si falla)
..\.venv\Scripts\python.exe main.py validate -i results/demo_grafo.json
# 3. Comparar las tres colas frente a Bellman-Ford y guardar el reporte JSON
..\.venv\Scripts\python.exe main.py compare -i results/demo_grafo.json -o results/demo_reporte.json
# 4. Auditar el resultado con el certificado independiente O(|V|+|E|) sin repetir Dijkstra
..\.venv\Scripts\python.exe main.py verify -i results/demo_grafo.json -r results/demo_reporte.json
# 5. Contrastar la poda heurística consistente de A* frente a Dijkstra punto a punto en CUSCO-6
..\.venv\Scripts\python.exe main.py astar --metric time --target E
cd ..
```

### Lista de verificación pre-entrega

Estado respecto al corte publicado en `origin/main` (`8f71bf4`, `14/12/2026`). La revisión actual en `ramaFRANKI` (`20/12/2026`) actualiza documentación y evidencias sobre esa misma base.

* [x] **Cuatro ramas fusionadas en `main`:** `ramaFRANKI` (`d096164`), `RamaRomario` (PR #2, `2ebc268`), `ramaAldo` (PR #3, `04cde33`) y `ramaYeni` (PR #4, `baea7e1`) ya están integradas en `origin/main` (144 commits en `8f71bf4`), sin ramas remotas sin fusionar.
* [x] **Informe y evidencias base en el repositorio:** `latex/main.pdf` compilado en `8c3af8c` y evidencias base regeneradas en `8f71bf4` (`docs/BITACORA_GITHUB.md`, `delivery_evidence.json` y `delivery_pilot.json` con 464 pruebas registradas: 380 Python, 44 Web y 40 Flutter).
* [ ] **Clon limpio en máquina nueva:** clonar el repositorio en otra carpeta o equipo, crear `.venv`, instalar `python/requirements.txt` y comprobar que la CLI y FastAPI arrancan sin archivos locales no versionados (`.env`).
* [ ] **Adjuntar los 3 Excel externos en la plataforma del curso:** subir `ficha_tecnica_AG_C07.xlsx` (hoja `Grupo 5`), `bitacora_grupal_proyecto_semestral_2026_II` y `ficha_individual_acumulativa_aprendizaje_AvanceI.xlsx`.
* [ ] **Recompilar APK móvil si se requieren los assets nuevos:** los archivos actuales de `apk-mobile/` se compilaron el `14/11/2026`, así que no incluyen los cambios posteriores de `mobile/assets/` hasta recompilar con Flutter.
* [ ] **Ensayo y defensa oral:** repasar la demostración de 5 pasos, los tests individuales y los tiempos de exposición del equipo.

---

## Despliegue y Variables de Entorno

El repositorio incluye [`Dockerfile`](Dockerfile) y [`render.yaml`](render.yaml) para servir Web + API en un solo servicio HTTPS (Render Blueprint). También puede generarse un paquete autónomo en `dist_publicable/` con:
```powershell
.\.venv\Scripts\python.exe -B python/scripts/build_publicable.py
```

| Variable | Por defecto | Uso |
| :--- | :--- | :--- |
| `PORT` | `8000` | Puerto de escucha HTTP |
| `RUTAS_CORS_ORIGINS` | vacío | Orígenes permitidos separados por coma (ej. `https://frankich99.github.io`) |
| `VITE_API_BASE_URL` | mismo origen | URL del backend al compilar `web/` en un dominio distinto |
| `OPENWEATHERMAP_API_KEY` / `TOMTOM_API_KEY` | vacío | Claves opcionales solo en el servidor (nunca subir `.env` ni usar `VITE_`) |

**Límites del contrato API (`/api/v1/catalog`):** máx. `5,000` nodos, `30,000` aristas, `2 MB` de carga útil; rutas inalcanzables devuelven `cost: null` y `path: []`; errores de validación devuelven HTTP `422`.

---

## Pruebas automatizadas (464 aprobadas)

```powershell
# Python: 380 pruebas (colas, DAryHeap, memoria, modelo, Dijkstra, A*, certificado, OSM, API)
.\.venv\Scripts\python.exe -m pytest python/tests -q

# Web: 44 pruebas (React, validaciones, fallback estático)
cd web; npm test; cd ..

# Móvil: 40 pruebas (contrato API, SQLite, 16 ejemplos, UI responsiva)
cd mobile; flutter test; cd ..
```

---

## Estructura del Repositorio

```text
.
├── README.md                # Documentación principal
├── VERSION                  # Versión canónica del sistema (1.5.0)
├── Dockerfile / render.yaml # Despliegue unificado Web + FastAPI
├── iniciar_local.bat        # Lanzador local Windows
├── apk-mobile/              # Instaladores APK Android (arm64 y universal)
├── colab/                   # Cuaderno didáctico Google Colab (.ipynb)
├── docs/                    # Insumos técnicos consumidos por scripts (DATOS_Y_MODELO, SEGUNDA_ENTREGA, BITACORA_GITHUB)
├── instancias_pruebas/      # 9 grafos didácticos (JSON, CSV/TXT y tablas)
├── latex/                   # Fuente modular del informe académico y main.pdf
├── mobile/                  # App Flutter (lib/, test/, assets/, android/)
├── python/                  # Solvers, colas, API FastAPI (web_api.py), CLI, scripts y tests
└── web/                     # App React 19 + TypeScript + MapLibre (src/, public/, tests/)
```

---

## Identidad Visual, Versiones y Licencia

* **Identidad UNSAAC:** granate `#681C32`, dorado `#8A6418`, tinta `#1F1B1C`, papel `#F7F3EA`; tipografía Georgia (títulos) y sans-serif tabular (datos).
* **Versiones:** `v1.5.0` (edición/pegado rápido de tablas, `instancias_pruebas/`, fórmulas con zoom y alto contraste en grafos) · `v1.2.1` (desglose climático, caché en `localStorage` y controles de mapa) · `v1.2.0` (migración oficial a React + FastAPI, cobertura OSM ampliada y retiro de Streamlit).
* **Licencia:** Proyecto académico de Algoritmos Avanzados (UNSAAC 2026-II) bajo licencia MIT.
