import 'dart:convert';

import 'package:flutter/foundation.dart';

import '../../core/config/app_config.dart';
import '../../core/network/api_client.dart';
import '../../core/network/api_exception.dart';
import '../../core/network/request_guard.dart';
import '../models/analysis_models.dart';
import '../models/instance_models.dart';
import 'settings_repository.dart';

class ConditionsRepository extends ChangeNotifier {
  ConditionsRepository({
    required this.apiClient,
    required this.settingsRepository,
  });

  final ApiClient apiClient;
  final SettingsRepository settingsRepository;
  final RequestGuard _weatherGuard = RequestGuard();
  final RequestGuard _trafficGuard = RequestGuard();

  ConditionsResponse? _liveWeather;
  ConditionsResponse? _savedWeather;
  ConditionsResponse? _liveTraffic;
  String? _lastWeatherProvider;
  bool _loadingWeather = false;
  bool _loadingTraffic = false;
  String? _errorMessage;
  bool _rememberKeys = false;
  int _keysRevision = 0;
  Map<String, String> _personalKeys = {
    'openweathermap': '',
    'tomtom': '',
  };
  bool _initialized = false;

  ConditionsResponse? get liveWeather => _liveWeather;
  ConditionsResponse? get savedWeather => _savedWeather;
  ConditionsResponse? get liveTraffic => _liveTraffic;
  bool get loadingWeather => _loadingWeather;
  bool get loadingTraffic => _loadingTraffic;
  bool get loading => _loadingWeather || _loadingTraffic;
  String? get errorMessage => _errorMessage;
  bool get rememberKeys => _rememberKeys;
  int get keysRevision => _keysRevision;
  String keyFor(String provider) => _personalKeys[provider] ?? '';

  void clearLiveWeather() {
    _weatherGuard.invalidateAll();
    _loadingWeather = false;
    _liveWeather = null;
    _lastWeatherProvider = null;
    _errorMessage = null;
    notifyListeners();
  }

  void clearLiveConditions() {
    _weatherGuard.invalidateAll();
    _trafficGuard.invalidateAll();
    _loadingWeather = false;
    _loadingTraffic = false;
    _liveWeather = null;
    _liveTraffic = null;
    _lastWeatherProvider = null;
    _errorMessage = null;
    notifyListeners();
  }

  Future<void> initialize() async {
    if (_initialized) return;
    _initialized = true;
    _rememberKeys = await settingsRepository.loadRememberProviderKeys();
    _personalKeys = await settingsRepository.loadProviderKeys();
    final rawWeather = await settingsRepository.loadSavedWeatherJson();
    if (rawWeather != null && rawWeather.isNotEmpty) {
      try {
        _savedWeather = ConditionsResponse.fromJson(
          jsonDecode(rawWeather) as Map<String, dynamic>,
        );
      } catch (_) {}
    }
    notifyListeners();
  }

  static bool samePoint(PointCoord? a, PointCoord? b) {
    if (a == null || b == null) return false;
    return (a.lat - b.lat).abs() <= 0.00001 && (a.lon - b.lon).abs() <= 0.00001;
  }

  Future<void> updatePersonalKey(String provider, String value) async {
    _personalKeys = {..._personalKeys, provider: value};
    await settingsRepository.saveProviderKeys(
      remember: _rememberKeys,
      keys: _personalKeys,
    );
    notifyListeners();
  }

  Future<void> setRememberKeys(bool value) async {
    _rememberKeys = value;
    await settingsRepository.saveProviderKeys(
      remember: value,
      keys: _personalKeys,
    );
    notifyListeners();
  }

  Future<void> forgetKeys() async {
    _rememberKeys = false;
    _keysRevision += 1;
    _personalKeys = {'openweathermap': '', 'tomtom': ''};
    await settingsRepository.forgetProviderKeys();
    notifyListeners();
  }

  Future<ConditionsResponse?> fetchCondition({
    required PointCoord point,
    required String provider,
  }) async {
    final isTraffic = provider == 'tomtom';
    final personalKey = (_personalKeys[provider] ?? '').trim();
    final sendsPersonalKey = provider != 'open-meteo' && personalKey.isNotEmpty;
    if (sendsPersonalKey && !AppConfig.isSecureOrLoopbackUrl(apiClient.baseUrl)) {
      const message =
          'Por seguridad, no se envían claves personales por HTTP remoto sin cifrar. Usa HTTPS o un servidor local (localhost/127.0.0.1/10.0.2.2).';
      _errorMessage = message;
      notifyListeners();
      throw const ApiException(
        kind: ApiErrorKind.validation,
        message: message,
      );
    }

    final guard = isTraffic ? _trafficGuard : _weatherGuard;
    final token = guard.nextToken();
    if (isTraffic) {
      _loadingTraffic = true;
    } else {
      if (_lastWeatherProvider != null && _lastWeatherProvider != provider) {
        _liveWeather = null;
      }
      _lastWeatherProvider = provider;
      _loadingWeather = true;
    }
    _errorMessage = null;
    notifyListeners();

    final body = <String, dynamic>{
      'point': point.toJson(),
      'provider': provider,
      if (sendsPersonalKey) 'key': personalKey,
    };

    try {
      final json = await apiClient.postJson('/conditions', body: body);
      if (!guard.isCurrent(token)) return null;
      final parsed = ConditionsResponse.fromJson(json);
      if (isTraffic) {
        _liveTraffic = parsed;
        _loadingTraffic = false;
      } else {
        _liveWeather = parsed;
        _loadingWeather = false;
      }
      _errorMessage = null;
      notifyListeners();
      return parsed;
    } on ApiException catch (err) {
      if (!guard.isCurrent(token)) return null;
      if (isTraffic) {
        _loadingTraffic = false;
      } else {
        _loadingWeather = false;
      }
      _errorMessage = err.message;
      notifyListeners();
      return null;
    } catch (err) {
      if (!guard.isCurrent(token)) return null;
      if (isTraffic) {
        _loadingTraffic = false;
      } else {
        _loadingWeather = false;
      }
      _errorMessage = 'Respuesta inesperada al consultar condiciones: $err';
      notifyListeners();
      return null;
    }
  }

  Future<void> saveLiveWeatherLocally() async {
    final current = _liveWeather;
    if (current?.observation == null) return;
    _savedWeather = current;
    final payload = {
      'kind': current!.kind,
      'requested': current.requested.toJson(),
      'fetched_at_utc': current.fetchedAtUtc,
      'multiplier': current.multiplier,
      'contributions': current.contributions,
      'observation': current.observation!.toJson(),
    };
    await settingsRepository.saveWeatherJson(jsonEncode(payload));
    notifyListeners();
  }

  Future<void> forgetSavedWeather() async {
    _savedWeather = null;
    await settingsRepository.forgetSavedWeather();
    notifyListeners();
  }
}
