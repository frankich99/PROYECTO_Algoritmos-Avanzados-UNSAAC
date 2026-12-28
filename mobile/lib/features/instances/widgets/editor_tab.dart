import 'package:flutter/material.dart';

import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/app_select_field.dart';
import '../../../core/widgets/state_views.dart';
import '../../../data/models/editable_graph.dart';

class EditorTab extends StatefulWidget {
  const EditorTab({
    super.key,
    required this.graph,
    required this.localErrors,
    required this.onChanged,
    required this.onSaveDraft,
    required this.onValidateServer,
    required this.onExportJson,
  });

  final EditableGraph? graph;
  final List<String> localErrors;
  final void Function(EditableGraph updated) onChanged;
  final VoidCallback onSaveDraft;
  final VoidCallback onValidateServer;
  final VoidCallback onExportJson;

  @override
  State<EditorTab> createState() => _EditorTabState();
}

class _EditorTabState extends State<EditorTab> {
  late TextEditingController _nameController;
  String? _lastGraphName;

  @override
  void initState() {
    super.initState();
    _lastGraphName = widget.graph?.name;
    _nameController = TextEditingController(text: widget.graph?.name ?? '');
  }

  @override
  void didUpdateWidget(covariant EditorTab oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (widget.graph?.name != _lastGraphName &&
        widget.graph?.name != _nameController.text) {
      _lastGraphName = widget.graph?.name;
      _nameController.text = widget.graph?.name ?? '';
    }
  }

  @override
  void dispose() {
    _nameController.dispose();
    super.dispose();
  }

  Future<void> _showNodeDialog({int? editIndex}) async {
    final g = widget.graph;
    if (g == null) return;
    final existing = editIndex != null ? g.nodes[editIndex] : null;
    final saved = await showDialog<EditableNode>(
      context: context,
      builder: (context) => _NodeEditorDialog(
        graph: g,
        editIndex: editIndex,
        existing: existing,
      ),
    );

    if (saved == null || !mounted) return;
    final nextNodes = List<EditableNode>.from(g.nodes);
    var nextEdges = g.edges;
    Object? nextDefaultSource = g.defaultSource;

    if (editIndex == null) {
      nextNodes.add(saved);
    } else {
      final oldIdStr = g.nodes[editIndex].idText;
      nextNodes[editIndex] = saved;
      if (oldIdStr != saved.idText) {
        nextEdges = g.edges.map((e) {
          final originMatch = e.origin.toString() == oldIdStr;
          final destMatch = e.destination.toString() == oldIdStr;
          if (!originMatch && !destMatch) return e;
          return e.copyWith(
            origin: originMatch ? saved.id : e.origin,
            destination: destMatch ? saved.id : e.destination,
          );
        }).toList();
        if (g.defaultSource != null && g.defaultSource.toString() == oldIdStr) {
          nextDefaultSource = saved.id;
        }
      }
    }
    widget.onChanged(
      g.copyWith(
        nodes: nextNodes,
        edges: nextEdges,
        defaultSource: nextDefaultSource,
      ),
    );
  }

  Future<void> _showEdgeDialog({int? editIndex}) async {
    final g = widget.graph;
    if (g == null) return;
    final existing = editIndex != null ? g.edges[editIndex] : null;
    final saved = await showDialog<EditableEdge>(
      context: context,
      builder: (context) => _EdgeEditorDialog(
        graph: g,
        existing: existing,
      ),
    );

    if (saved == null || !mounted) return;
    final nextEdges = List<EditableEdge>.from(g.edges);
    if (editIndex == null) {
      nextEdges.add(saved);
    } else {
      nextEdges[editIndex] = saved;
    }

    final nextNodes = List<EditableNode>.from(g.nodes);
    final existingIds = nextNodes.map((n) => n.idText).toSet();
    for (final end in [saved.origin, saved.destination]) {
      if (existingIds.add(end.toString())) {
        nextNodes.add(EditableNode(id: end));
      }
    }
    widget.onChanged(g.copyWith(nodes: nextNodes, edges: nextEdges));
  }

  @override
  Widget build(BuildContext context) {
    final g = widget.graph;
    if (g == null) {
      return const EmptyStateView(
        icon: Icons.edit_off_outlined,
        title: 'Instancia de solo lectura',
        message: 'Los snapshots OSM de Cusco no se editan celda por celda. Selecciona un ejemplo editable, crea un borrador o importa un archivo JSON/CSV/TXT.',
      );
    }

    return ListView(
      padding: const EdgeInsets.all(16),
      children: [
        if (widget.localErrors.isNotEmpty) ...[
          ErrorStateBanner(
            message:
                'Revisa el formato: ${widget.localErrors.join(' · ')}. La validación definitiva se realiza en el servidor.',
          ),
          const SizedBox(height: 12),
        ],
        Card(
          child: Padding(
            padding: const EdgeInsets.all(14),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  'Propiedades del grafo',
                  style: Theme.of(context).textTheme.titleMedium,
                ),
                const SizedBox(height: 10),
                TextField(
                  controller: _nameController,
                  decoration: const InputDecoration(
                    labelText: 'Nombre de la instancia',
                  ),
                  onChanged: (val) => widget.onChanged(g.copyWith(name: val)),
                ),
                const SizedBox(height: 8),
                SwitchListTile(
                  contentPadding: EdgeInsets.zero,
                  title: const Text('Grafo dirigido'),
                  subtitle: Text(
                    g.directed
                        ? 'Cada arista va solo de origen → destino.'
                        : 'Las aristas se consideran en ambos sentidos.',
                  ),
                  value: g.directed,
                  onChanged: (v) => widget.onChanged(g.copyWith(directed: v)),
                ),
                const SizedBox(height: 6),
                Wrap(
                  spacing: 8,
                  runSpacing: 8,
                  children: [
                    FilledButton.icon(
                      onPressed: widget.onValidateServer,
                      icon: const Icon(Icons.verified_outlined, size: 18),
                      label: const Text('Validar en el servidor'),
                    ),
                    OutlinedButton.icon(
                      onPressed: widget.onSaveDraft,
                      icon: const Icon(Icons.save_outlined, size: 18),
                      label: const Text('Guardar borrador'),
                    ),
                    OutlinedButton.icon(
                      onPressed: widget.onExportJson,
                      icon: const Icon(Icons.share_outlined, size: 18),
                      label: const Text('Exportar / Compartir'),
                    ),
                  ],
                ),
              ],
            ),
          ),
        ),
        const SizedBox(height: 14),
        Card(
          child: Padding(
            padding: const EdgeInsets.all(14),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  children: [
                    Expanded(
                      child: Text(
                        'Vértices (${g.nodes.length})',
                        style: Theme.of(context).textTheme.titleMedium,
                      ),
                    ),
                    OutlinedButton.icon(
                      onPressed: () => _showNodeDialog(),
                      icon: const Icon(Icons.add, size: 18),
                      label: const Text('Agregar'),
                    ),
                  ],
                ),
                const SizedBox(height: 8),
                if (g.nodes.length > 80)
                  Text(
                    'Mostrando los primeros 80 de ${g.nodes.length} vértices para mantener fluidez táctil.',
                    style: Theme.of(context).textTheme.bodySmall,
                  ),
                const SizedBox(height: 6),
                for (var i = 0; i < g.nodes.length && i < 80; i++)
                  ListTile(
                    dense: true,
                    contentPadding: EdgeInsets.zero,
                    leading: CircleAvatar(
                      radius: 16,
                      backgroundColor: AppTheme.maroonSoft,
                      child: Text(
                        g.nodes[i].idText.length > 3
                            ? '${i + 1}'
                            : g.nodes[i].idText,
                        style: const TextStyle(
                          fontSize: 11,
                          fontWeight: FontWeight.w700,
                          color: AppTheme.maroon,
                        ),
                      ),
                    ),
                    title: Text(
                      g.nodes[i].name != null
                          ? '${g.nodes[i].idText} · ${g.nodes[i].name}'
                          : g.nodes[i].idText,
                    ),
                    subtitle:
                        (g.nodes[i].x != null && g.nodes[i].y != null)
                            ? Text('(${g.nodes[i].x}, ${g.nodes[i].y})')
                            : (g.nodes[i].lat != null && g.nodes[i].lon != null)
                                ? Text(
                                    'lat ${g.nodes[i].lat}, lon ${g.nodes[i].lon}',
                                  )
                                : null,
                    trailing: Row(
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        IconButton(
                          tooltip: 'Editar vértice',
                          icon: const Icon(Icons.edit_outlined, size: 20),
                          onPressed: () => _showNodeDialog(editIndex: i),
                        ),
                        IconButton(
                          tooltip: 'Quitar vértice',
                          icon: const Icon(Icons.delete_outline, size: 20),
                          onPressed: () {
                            final removedId = g.nodes[i].idText;
                            final nextNodes = List<EditableNode>.from(g.nodes)
                              ..removeAt(i);
                            final nextEdges = g.edges
                                .where(
                                  (e) =>
                                      e.origin.toString() != removedId &&
                                      e.destination.toString() != removedId,
                                )
                                .toList();
                            widget.onChanged(
                              g.copyWith(
                                nodes: nextNodes,
                                edges: nextEdges,
                                clearDefaultSource:
                                    g.defaultSource?.toString() == removedId,
                              ),
                            );
                          },
                        ),
                      ],
                    ),
                  ),
              ],
            ),
          ),
        ),
        const SizedBox(height: 14),
        Card(
          child: Padding(
            padding: const EdgeInsets.all(14),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  children: [
                    Expanded(
                      child: Text(
                        'Aristas (${g.edges.length})',
                        style: Theme.of(context).textTheme.titleMedium,
                      ),
                    ),
                    OutlinedButton.icon(
                      onPressed: () => _showEdgeDialog(),
                      icon: const Icon(Icons.add, size: 18),
                      label: const Text('Agregar'),
                    ),
                  ],
                ),
                const SizedBox(height: 8),
                if (g.edges.length > 100)
                  Text(
                    'Mostrando las primeras 100 de ${g.edges.length} aristas; la exportación guarda todas.',
                    style: Theme.of(context).textTheme.bodySmall,
                  ),
                const SizedBox(height: 6),
                for (var i = 0; i < g.edges.length && i < 100; i++)
                  ListTile(
                    dense: true,
                    contentPadding: EdgeInsets.zero,
                    title: Text(
                      '${g.edges[i].origin} ${g.directed ? '→' : '↔'} ${g.edges[i].destination}',
                      style: const TextStyle(fontWeight: FontWeight.w600),
                    ),
                    subtitle: Text(
                      g.edges[i].isRoadEdge
                          ? '${g.edges[i].lengthM} m · ${g.edges[i].streetType ?? 'calle_centro'} (${g.edges[i].gradientPct ?? 0}%)${g.edges[i].streetName != null ? ' · ${g.edges[i].streetName}' : ''}'
                          : 'Peso: ${g.edges[i].weight}',
                      style: const TextStyle(
                        fontFeatures: AppTheme.tabularFigures,
                      ),
                    ),
                    trailing: Row(
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        IconButton(
                          tooltip: 'Editar arista',
                          icon: const Icon(Icons.edit_outlined, size: 20),
                          onPressed: () => _showEdgeDialog(editIndex: i),
                        ),
                        IconButton(
                          tooltip: 'Quitar arista',
                          icon: const Icon(Icons.delete_outline, size: 20),
                          onPressed: () {
                            final nextEdges = List<EditableEdge>.from(g.edges)
                              ..removeAt(i);
                            widget.onChanged(g.copyWith(edges: nextEdges));
                          },
                        ),
                      ],
                    ),
                  ),
              ],
            ),
          ),
        ),
      ],
    );
  }
}

class _NodeEditorDialog extends StatefulWidget {
  const _NodeEditorDialog({
    required this.graph,
    this.editIndex,
    this.existing,
  });

  final EditableGraph graph;
  final int? editIndex;
  final EditableNode? existing;

  @override
  State<_NodeEditorDialog> createState() => _NodeEditorDialogState();
}

class _NodeEditorDialogState extends State<_NodeEditorDialog> {
  late final TextEditingController _idCtrl;
  late final TextEditingController _nameCtrl;
  late final TextEditingController _xCtrl;
  late final TextEditingController _yCtrl;
  String? _error;

  @override
  void initState() {
    super.initState();
    final existing = widget.existing;
    _idCtrl = TextEditingController(text: existing?.idText ?? '');
    _nameCtrl = TextEditingController(text: existing?.name ?? '');
    _xCtrl = TextEditingController(
      text: existing?.x?.toString() ?? existing?.lon?.toString() ?? '',
    );
    _yCtrl = TextEditingController(
      text: existing?.y?.toString() ?? existing?.lat?.toString() ?? '',
    );
  }

  @override
  void dispose() {
    _idCtrl.dispose();
    _nameCtrl.dispose();
    _xCtrl.dispose();
    _yCtrl.dispose();
    super.dispose();
  }

  void _submit() {
    final g = widget.graph;
    final existing = widget.existing;
    final rawId = _idCtrl.text.trim();
    if (rawId.isEmpty) {
      setState(() => _error = 'Ingresa un identificador.');
      return;
    }
    final duplicate = g.nodes.asMap().entries.any(
      (entry) => entry.key != widget.editIndex && entry.value.idText == rawId,
    );
    if (duplicate) {
      setState(() => _error = 'Ya existe un vértice con el ID «$rawId».');
      return;
    }
    final xText = _xCtrl.text.trim();
    final yText = _yCtrl.text.trim();
    if (xText.isNotEmpty != yText.isNotEmpty) {
      setState(
        () => _error =
            'Completa ambas coordenadas (X/Lon e Y/Lat) o deja ambas vacías.',
      );
      return;
    }
    final xVal = xText.isEmpty ? null : double.tryParse(xText);
    final yVal = yText.isEmpty ? null : double.tryParse(yText);
    if ((xText.isNotEmpty && (xVal == null || !xVal.isFinite)) ||
        (yText.isNotEmpty && (yVal == null || !yVal.isFinite))) {
      setState(() => _error = 'Las coordenadas deben ser numéricas finitas.');
      return;
    }

    final resolvedId = existing != null && existing.idText == rawId
        ? existing.id
        : g.resolveTypedId(rawId);
    final isGeo = existing?.lon != null || existing?.lat != null;
    Navigator.pop(
      context,
      EditableNode(
        id: resolvedId,
        name: _nameCtrl.text.trim().isEmpty ? null : _nameCtrl.text.trim(),
        x: isGeo ? null : xVal,
        y: isGeo ? null : yVal,
        lon: isGeo ? xVal : null,
        lat: isGeo ? yVal : null,
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return AlertDialog(
      title: Text(
        widget.existing == null ? 'Agregar vértice' : 'Editar vértice',
      ),
      content: SingleChildScrollView(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            TextField(
              controller: _idCtrl,
              decoration: const InputDecoration(
                labelText: 'Identificador (ej. A o 1)',
              ),
            ),
            const SizedBox(height: 10),
            TextField(
              controller: _nameCtrl,
              decoration: const InputDecoration(
                labelText: 'Nombre descriptivo (opcional)',
              ),
            ),
            const SizedBox(height: 10),
            Row(
              children: [
                Expanded(
                  child: TextField(
                    controller: _xCtrl,
                    keyboardType: const TextInputType.numberWithOptions(
                      signed: true,
                      decimal: true,
                    ),
                    decoration: const InputDecoration(labelText: 'X / Lon'),
                  ),
                ),
                const SizedBox(width: 8),
                Expanded(
                  child: TextField(
                    controller: _yCtrl,
                    keyboardType: const TextInputType.numberWithOptions(
                      signed: true,
                      decimal: true,
                    ),
                    decoration: const InputDecoration(labelText: 'Y / Lat'),
                  ),
                ),
              ],
            ),
            if (_error != null) ...[
              const SizedBox(height: 10),
              Text(_error!, style: const TextStyle(color: AppTheme.errorRed)),
            ],
          ],
        ),
      ),
      actions: [
        TextButton(
          onPressed: () => Navigator.pop(context),
          child: const Text('Cancelar'),
        ),
        FilledButton(onPressed: _submit, child: const Text('Guardar')),
      ],
    );
  }
}

class _EdgeEditorDialog extends StatefulWidget {
  const _EdgeEditorDialog({
    required this.graph,
    this.existing,
  });

  final EditableGraph graph;
  final EditableEdge? existing;

  @override
  State<_EdgeEditorDialog> createState() => _EdgeEditorDialogState();
}

class _EdgeEditorDialogState extends State<_EdgeEditorDialog> {
  late final TextEditingController _originCtrl;
  late final TextEditingController _destCtrl;
  late final TextEditingController _weightCtrl;
  late final TextEditingController _lengthCtrl;
  late final TextEditingController _gradientCtrl;
  late final TextEditingController _streetCtrl;
  late String _streetType;
  late bool _roadMode;
  String? _error;

  @override
  void initState() {
    super.initState();
    final g = widget.graph;
    final existing = widget.existing;
    _originCtrl = TextEditingController(
      text: existing?.origin.toString() ??
          (g.nodes.isNotEmpty ? g.nodes.first.idText : ''),
    );
    _destCtrl = TextEditingController(
      text: existing?.destination.toString() ??
          (g.nodes.length > 1 ? g.nodes[1].idText : ''),
    );
    _weightCtrl = TextEditingController(
      text: existing?.weight?.toString() ?? '1',
    );
    _lengthCtrl = TextEditingController(
      text: existing?.lengthM?.toString() ?? '',
    );
    _gradientCtrl = TextEditingController(
      text: existing?.gradientPct?.toString() ?? '0',
    );
    _streetCtrl = TextEditingController(text: existing?.streetName ?? '');
    _streetType = existing?.streetType ?? 'calle_centro';
    _roadMode = existing?.isRoadEdge ?? g.isRoadBased;
  }

  @override
  void dispose() {
    _originCtrl.dispose();
    _destCtrl.dispose();
    _weightCtrl.dispose();
    _lengthCtrl.dispose();
    _gradientCtrl.dispose();
    _streetCtrl.dispose();
    super.dispose();
  }

  void _submit() {
    final g = widget.graph;
    final uRaw = _originCtrl.text.trim();
    final vRaw = _destCtrl.text.trim();
    if (uRaw.isEmpty || vRaw.isEmpty) {
      setState(() => _error = 'Origen y destino son obligatorios.');
      return;
    }
    final u = g.resolveTypedId(uRaw);
    final v = g.resolveTypedId(vRaw);
    if (_roadMode) {
      final len = double.tryParse(_lengthCtrl.text.trim());
      if (len == null || !len.isFinite || len < 0) {
        setState(() => _error = 'Ingresa una longitud >= 0 en metros.');
        return;
      }
      final gradText = _gradientCtrl.text.trim();
      final double grad;
      if (gradText.isEmpty) {
        grad = 0.0;
      } else {
        final parsedGrad = double.tryParse(gradText);
        if (parsedGrad == null || !parsedGrad.isFinite) {
          setState(() => _error = 'La pendiente debe ser un número finito.');
          return;
        }
        grad = parsedGrad;
      }
      Navigator.pop(
        context,
        EditableEdge(
          origin: u,
          destination: v,
          lengthM: len,
          streetType: _streetType,
          gradientPct: grad,
          streetName: _streetCtrl.text.trim().isEmpty
              ? null
              : _streetCtrl.text.trim(),
        ),
      );
    } else {
      final w = double.tryParse(_weightCtrl.text.trim());
      if (w == null || !w.isFinite || w < 0) {
        setState(() => _error = 'El peso debe ser un número finito >= 0.');
        return;
      }
      Navigator.pop(
        context,
        EditableEdge(origin: u, destination: v, weight: w),
      );
    }
  }

  @override
  Widget build(BuildContext context) {
    return AlertDialog(
      title: Text(widget.existing == null ? 'Agregar arista' : 'Editar arista'),
      content: SingleChildScrollView(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            TextField(
              controller: _originCtrl,
              decoration: const InputDecoration(labelText: 'Origen'),
            ),
            const SizedBox(height: 10),
            TextField(
              controller: _destCtrl,
              decoration: const InputDecoration(labelText: 'Destino'),
            ),
            const SizedBox(height: 10),
            SwitchListTile(
              contentPadding: EdgeInsets.zero,
              title: const Text('Atributos viales (m / pendiente)'),
              value: _roadMode,
              onChanged: (v) => setState(() => _roadMode = v),
            ),
            if (!_roadMode)
              TextField(
                controller: _weightCtrl,
                keyboardType: const TextInputType.numberWithOptions(
                  signed: true,
                  decimal: true,
                ),
                decoration: const InputDecoration(labelText: 'Peso (>= 0)'),
              )
            else ...[
              TextField(
                controller: _lengthCtrl,
                keyboardType: const TextInputType.numberWithOptions(
                  decimal: true,
                ),
                decoration: const InputDecoration(labelText: 'Longitud (m)'),
              ),
              const SizedBox(height: 10),
              AppSelectField<String>(
                label: 'Tipo de vía',
                value: _streetType,
                options: const [
                  SelectOption(
                    value: 'avenida',
                    label: 'Avenida (35 km/h)',
                    subtitle: 'Vía principal de mayor velocidad nominal',
                  ),
                  SelectOption(
                    value: 'calle_centro',
                    label: 'Calle centro (15 km/h)',
                    subtitle: 'Calzada urbana intermedia',
                  ),
                  SelectOption(
                    value: 'calle_residencial',
                    label: 'Calle residencial',
                    subtitle: 'Vía barrial con menor sensibilidad al tráfico',
                  ),
                  SelectOption(
                    value: 'peatonal',
                    label: 'Peatonal (8 km/h)',
                    subtitle: 'Pasaje o vía restringida',
                  ),
                ],
                onChanged: (v) => setState(() => _streetType = v),
              ),
              const SizedBox(height: 10),
              TextField(
                controller: _gradientCtrl,
                keyboardType: const TextInputType.numberWithOptions(
                  signed: true,
                  decimal: true,
                ),
                decoration: const InputDecoration(labelText: 'Pendiente (%)'),
              ),
              const SizedBox(height: 10),
              TextField(
                controller: _streetCtrl,
                decoration: const InputDecoration(
                  labelText: 'Nombre de calle (opcional)',
                ),
              ),
            ],
            if (_error != null) ...[
              const SizedBox(height: 10),
              Text(_error!, style: const TextStyle(color: AppTheme.errorRed)),
            ],
          ],
        ),
      ),
      actions: [
        TextButton(
          onPressed: () => Navigator.pop(context),
          child: const Text('Cancelar'),
        ),
        FilledButton(onPressed: _submit, child: const Text('Guardar')),
      ],
    );
  }
}
