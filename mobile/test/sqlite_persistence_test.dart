import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:rutas_cusco_mobile/core/network/api_client.dart';
import 'package:rutas_cusco_mobile/data/local/app_database.dart';
import 'package:rutas_cusco_mobile/data/models/instance_models.dart';
import 'package:rutas_cusco_mobile/data/models/route_models.dart';
import 'package:rutas_cusco_mobile/data/repositories/instance_repository.dart';
import 'package:rutas_cusco_mobile/data/repositories/route_repository.dart';
import 'package:sqflite_common_ffi/sqflite_ffi.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();
  sqfliteFfiInit();

  test('SQLite interno guarda copias editables, redes generadas completas y sobrevive recarga', () async {
    final db = AppDatabase(
      factory: databaseFactoryFfi,
      customPath: inMemoryDatabasePath,
    );
    addTearDown(db.close);

    final mockClient = ApiClient(
      baseUrl: 'https://rutas-cusco-unsaac.onrender.com',
      httpClient: MockClient((request) async {
        if (request.url.path == '/api/v1/instances/export') {
          return http.Response(
            jsonEncode({
              'format': 'rutas-cusco-instance-v1',
              'api_version': '1.5.0',
              'generator_version': '1.0.0',
              'nodes': 5,
              'edges': 8,
              'metric': 'weight',
              'instance': {
                'name': 'sparse_n5_m8_s0',
                'directed': true,
                'metric': 'weight',
                'source': 'N0',
                'nodes': ['N0', 'N1', 'N2', 'N3', 'N4'],
                'edges': [
                  {'origin': 'N0', 'destination': 'N1', 'weight': 10},
                  {'origin': 'N1', 'destination': 'N2', 'weight': 12},
                  {'origin': 'N2', 'destination': 'N3', 'weight': 14},
                  {'origin': 'N3', 'destination': 'N4', 'weight': 16},
                  {'origin': 'N0', 'destination': 'N2', 'weight': 25},
                  {'origin': 'N1', 'destination': 'N3', 'weight': 30},
                  {'origin': 'N2', 'destination': 'N4', 'weight': 35},
                  {'origin': 'N0', 'destination': 'N4', 'weight': 70},
                ],
                'metadata': {
                  'generator': 'sparse',
                  'generator_version': '1.0.0',
                  'seed': 0,
                  'nodes': 5,
                },
              },
            }),
            200,
          );
        }
        return http.Response('{}', 404);
      }),
    );

    final repo = InstanceRepository(apiClient: mockClient, database: db);
    await repo.initialize();

    final cusco = repo.examples.firstWhere((e) => e.id == 'cusco_didactico_6');
    final copy = await repo.duplicateExampleToDraft(cusco);
    expect(copy.sourceKind, 'example_copy');
    expect(copy.nodesCount, 6);
    expect(copy.edgesCount, 9);

    final generated = await repo.generateOfficialAndSave(
      generator: 'sparse',
      seed: 0,
      nodes: 5,
    );
    expect(generated.sourceKind, 'generated');
    expect(generated.nodesCount, 5);
    expect(generated.edgesCount, 8);
    expect(generated.isValidServer, isTrue);
    expect(generated.generatorMetaJson, contains('"seed":0'));

    // Simula reapertura de la app leyendo desde la misma BD SQLite local.
    final repoReloaded = InstanceRepository(apiClient: mockClient, database: db);
    await repoReloaded.initialize();
    expect(repoReloaded.savedInstances.length, 2);

    await repoReloaded.deleteSavedRecord(copy.id);
    expect(repoReloaded.savedInstances.length, 1);
  });

  test('AppDatabase.open concurrente reutiliza la misma conexión', () async {
    final db = AppDatabase(
      factory: databaseFactoryFfi,
      customPath: inMemoryDatabasePath,
    );
    addTearDown(db.close);

    final opened = await Future.wait([db.open(), db.open(), db.open()]);
    expect(identical(opened[0], opened[1]), isTrue);
    expect(identical(opened[1], opened[2]), isTrue);
  });

  test('RouteRepository.openSavedRoute soporta cost null, restaura request y tolera JSON corrupto', () async {
    final db = AppDatabase(
      factory: databaseFactoryFfi,
      customPath: inMemoryDatabasePath,
    );
    addTearDown(db.close);

    final client = ApiClient(
      baseUrl: 'https://rutas-cusco-unsaac.onrender.com',
      httpClient: MockClient((_) async => http.Response('{}', 404)),
    );
    addTearDown(client.dispose);

    final repo = RouteRepository(apiClient: client, database: db);
    await repo.initialize();

    const sampleRequest = RouteRequest(
      instance: InstanceSpec(kind: 'center'),
      metric: 'distance',
      source: 'A',
      target: 'Z',
      algorithm: 'astar',
      queue: '4ary_heap',
    );
    final unreachableResponse = jsonEncode({
      'network': 'center',
      'coverage': 'center',
      'counts': {'nodes': 2, 'edges': 0},
      'metric': 'distance',
      'unit': 'm',
      'source': 'A',
      'target': 'Z',
      'source_snap': null,
      'target_snap': null,
      'result': {
        'algorithm': 'astar',
        'queue': '4ary_heap',
        'cost': null,
        'path': [],
        'edges': [],
        'length_m': null,
        'time_sec': null,
        'path_geometry': [],
        'expanded': 1,
        'relaxations': 0,
        'decrease_key': 0,
        'elapsed_ms_single_run': 0.05,
      },
      'comparisons': [],
      'path_coords': [],
      'scenario': {'kind': 'nominal', 'factor': 1.0},
      'geometry_quality': 'node_chords_only',
      'warning': null,
    });

    final nullCostRecord = SavedRouteRecord(
      id: 'route_null_1',
      title: 'Sin camino',
      instanceName: 'center',
      metric: 'distance',
      unit: 'm',
      sourceLabel: 'A',
      targetLabel: 'Z',
      cost: null,
      requestJson: jsonEncode(sampleRequest.toJson()),
      responseJson: unreachableResponse,
      createdAt: '2026-12-28T00:00:00Z',
    );
    await db.upsertRoute(nullCostRecord);
    final storedRoutes = await db.listRoutes();
    final reloadedNullCost = storedRoutes.firstWhere((r) => r.id == 'route_null_1');
    expect(reloadedNullCost.cost, isNull);

    repo.openSavedRoute(reloadedNullCost);
    expect(repo.errorMessage, isNull);
    expect(repo.isSavedOfflineView, isTrue);
    expect(repo.currentResponse?.result.cost, isNull);
    expect(repo.lastRequest, isNotNull);
    expect(repo.lastRequest!.instance.kind, 'center');
    expect(repo.lastRequest!.metric, 'distance');
    expect(repo.lastRequest!.algorithm, 'astar');

    final missingRequestRecord = SavedRouteRecord(
      id: 'route_req_corrupt',
      title: 'Sin request válido',
      instanceName: 'center',
      metric: 'distance',
      unit: 'm',
      sourceLabel: 'A',
      targetLabel: 'Z',
      cost: null,
      requestJson: '{corrupt',
      responseJson: unreachableResponse,
      createdAt: '2026-12-28T00:01:00Z',
    );
    repo.openSavedRoute(missingRequestRecord);
    expect(repo.errorMessage, isNull);
    expect(repo.lastRequest, isNull);

    final corruptResponseRecord = SavedRouteRecord(
      id: 'route_corrupt_1',
      title: 'Dañado',
      instanceName: 'center',
      metric: 'time',
      unit: 's',
      sourceLabel: 'A',
      targetLabel: 'B',
      cost: null,
      requestJson: '{}',
      responseJson: '{no-es-json',
      createdAt: '2026-12-28T00:02:00Z',
    );
    repo.openSavedRoute(corruptResponseRecord);
    expect(repo.errorMessage, isNotNull);
    expect(repo.lastRequest, isNull);
  });
}
