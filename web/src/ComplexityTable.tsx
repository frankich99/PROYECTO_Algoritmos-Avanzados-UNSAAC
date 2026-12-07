export default function ComplexityTable() {
  return <section className="section-space" id="complejidad">
    <h2>Complejidad y correspondencia modelo-código</h2>
    <p>V = vértices, E = aristas, n = elementos de la cola. Se separa el núcleo algorítmico de la reconstrucción de caminos y del trazado.</p>
    <div className="table-scroll"><table><caption>Operaciones y costo espacial de las colas de prioridad</caption>
      <thead><tr><th>Cola</th><th>Insertar</th><th>Extraer mínimo</th><th>Disminuir clave</th><th>Espacio auxiliar</th><th>Tipo de cota</th></tr></thead>
      <tbody>
        <tr><th scope="row">Binaria</th><td>O(log n)</td><td>O(log n)</td><td>O(log n)</td><td>O(n) arreglo + tabla pos</td><td>Peor caso</td></tr>
        <tr><th scope="row">4-aria</th><td>O(log₄ n)</td><td>O(4 log₄ n)</td><td>O(log₄ n)</td><td>O(n) arreglo + tabla pos</td><td>Peor caso; d = 4 constante</td></tr>
        <tr><th scope="row">Fibonacci</th><td>O(1)</td><td>O(log n)</td><td>O(1)</td><td>O(n) nodos enlazados (8 campos + mapa)</td><td>Amortizada; una operación aislada puede costar O(n)</td></tr>
      </tbody>
    </table></div>
    <div className="table-scroll"><table><caption>Núcleo algorítmico, sin traza ni todos los caminos</caption>
      <thead><tr><th>Alternativa</th><th>Tiempo</th><th>Espacio auxiliar</th><th>Operación dominante</th></tr></thead>
      <tbody>
        <tr><th scope="row">Dijkstra binario / 4-ario</th><td>O((V + E) log V), peor caso</td><td>O(V)</td><td>Extracciones y disminuciones de clave</td></tr>
        <tr><th scope="row">Dijkstra Fibonacci</th><td>O(E + V log V), amortizado</td><td>O(V)</td><td>Relajaciones y consolidación</td></tr>
        <tr><th scope="row">A* consistente</th><td>Misma cota que Dijkstra según la cola</td><td>O(V)</td><td>Relajaciones y evaluación de h</td></tr>
        <tr><th scope="row">Dijkstra con arreglo (referencia)</th><td>O(V² + E), peor caso</td><td>O(V)</td><td>Búsqueda lineal del mínimo</td></tr>
        <tr><th scope="row">Bellman-Ford (referencia)</th><td>O(VE), peor caso</td><td>O(V)</td><td>Pasadas sobre todas las aristas</td></tr>
      </tbody>
    </table></div>
    <div className="table-scroll"><table><caption>Correspondencia entre el modelo matemático G = (V, E, w) y la implementación (AG-C7.3)</caption>
      <thead><tr><th>Componente del modelo</th><th>Definición formal</th><th>Implementación verificable</th></tr></thead>
      <tbody>
        <tr><th scope="row">Grafo G = (V, E, w)</th><td>Vértices finitos, aristas dirigidas y pesos w(u, v) ≥ 0</td><td><code>python/src/io/graph_io.py</code> (<code>GraphInstance</code>, <code>validate_graph</code>)</td></tr>
        <tr><th scope="row">Costo vial ilustrativo</th><td>w = (L / v_nom) · (1 + 2.5 max(0, θ)) · Ω_clima · Ω_tráfico</td><td><code>python/src/utils/cost_model.py</code> (<code>CuscoCostModel.calculate_cost</code>)</td></tr>
        <tr><th scope="row">Red real OSM Cusco</th><td>Snapshot dirigido con <code>travel_time_sec</code> y geometría WGS84</td><td><code>python/src/io/osm_loader.py</code> (<code>load_snapshot</code>)</td></tr>
        <tr><th scope="row">Cola abstracta Q</th><td>Interfaz <code>insert</code>, <code>extract_min</code>, <code>decrease_key</code></td><td><code>python/src/datastructures/</code> (<code>IndexedMinHeap</code>, <code>DAryHeap</code>, <code>FibonacciHeap</code>)</td></tr>
        <tr><th scope="row">Solvers y heurística h</th><td>Relajación voraz y escala admisible λ = min(w / ‖Δx‖)</td><td><code>python/src/algorithms/dijkstra.py</code> y <code>a_star.py</code></td></tr>
        <tr><th scope="row">Certificado de optimalidad</th><td>d[s] = 0, d[v] ≤ d[u] + w y árbol de predecesores ajustado</td><td><code>python/src/verification/certificate.py</code> (<code>verify_shortest_paths</code>)</td></tr>
      </tbody>
    </table></div>
    <p>El grafo ocupa O(V + E). Validar y calibrar la heurística cuesta O(V + E); si h = 0, A* no obtiene una ventaja heurística. No se afirma una cota promedio sin un modelo probabilístico. En Python, el costo espacial real por nodo de <code>FibonacciHeap</code> supera al de los arreglos contiguos por la sobrecarga de objetos <code>FibNode</code> y referencias circulares.</p>
    <p className="fineprint">Opciones adicionales: reconstruir todos los caminos puede requerir O(V²) de tiempo y espacio; guardar la traza completa añade O(V² log V + E) de tiempo y O(V² + E) de espacio en el peor caso. Los perfiles de tiempo y memoria desactivan ambas opciones.</p>
  </section>
}
