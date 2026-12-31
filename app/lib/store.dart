/// The stations kept on the phone, and keeping them up to date.
///
/// The folder is the record of what is held: `packages/MYB-<hash>.sqlite` is Marylebone. A new version is
/// unpacked and checked beside the old one before the old one goes, so a failed update loses nothing, and
/// the background update and the open app can both work here safely.
library;

import 'dart:async';
import 'dart:collection';
import 'dart:convert';
import 'dart:io';
import 'dart:isolate';

import 'package:crypto/crypto.dart';
import 'package:flutter/foundation.dart';

import 'clock.dart';
import 'downloads.dart';

const _format = 1; // the newest layout of the downloads this app can read

typedef Entry = ({String hash, int download, int size});

/// What the server has, from its index.json.
class Index {
  Index(this.text, this.tag) {
    final json = jsonDecode(text) as Map<String, dynamic>;
    format = json['format'] as int;
    if (format > _format) return; // its other contents may be laid out differently
    built = parseDate(json['built'] as String);
    first = parseDate(json['first'] as String);
    last = parseDate(json['last'] as String);
    final history = json['history'] as Map<String, dynamic>? ?? const {};
    historyFirst = _date(history['first']);
    historyLast = _date(history['last']);
    (json['packages'] as Map<String, dynamic>).forEach((crs, entry) {
      if (RegExp(r'^[A-Z0-9]{3}$').hasMatch(crs)) packages[crs] = _entry(entry as List);
    });
  }

  static DateTime? _date(Object? text) => text is String ? parseDate(text) : null;

  static Entry _entry(List entry) {
    final [hash as String, download as int, size as int, ...] = entry;
    if (!RegExp(r'^[0-9a-f]{12}$').hasMatch(hash)) throw const FormatException('Unexpected hash');
    return (hash: hash, download: download, size: size);
  }

  final String text;
  final String? tag;
  late final int format;
  late final DateTime built, first, last;
  late final DateTime? historyFirst, historyLast;
  final packages = <String, Entry>{};
}

enum Holding { ready, updating, downloading, waiting, failed, noTrains }

class Store extends ChangeNotifier {
  Store(this.folder, this.source, {this.onFreeNetwork = _always, this.today = _ukToday});

  final Directory folder;
  final Source source;

  /// Whether the phone is on Wi-Fi, or anything else that isn't mobile data.
  final Future<bool> Function() onFreeNetwork;
  final DateTime Function() today;
  static Future<bool> _always() async => true;
  static DateTime _ukToday() => dateOf(ukTime(DateTime.now()));

  Index? index;
  bool needsNewApp = false, mobileData = false, checking = false;
  String? checkError;

  /// Codes of the ticked stations, in the order they were ticked.
  final chosen = <String>[];
  final _held = <String, String>{}; // station: hash
  final _progress = <String, double>{}; // stations downloading now
  final _errors = <String, String>{};
  final _queue = Queue<String>();
  int _workers = 0;
  DateTime? _checked;

  Directory get _packages => Directory('${folder.path}/packages');
  File get _settings => File('${folder.path}/settings.json');
  File get _index => File('${folder.path}/index.json');

  /// Reads what's on the phone. Also called when the app is reopened, as a background update may have run.
  void load() {
    _packages.createSync(recursive: true);
    if (_settings.existsSync()) {
      final json = jsonDecode(_settings.readAsStringSync()) as Map<String, dynamic>;
      chosen
        ..clear()
        ..addAll((json['stations'] as List).cast<String>());
      mobileData = json['mobileData'] as bool;
    }
    if (_index.existsSync()) {
      try {
        final json = jsonDecode(_index.readAsStringSync()) as Map<String, dynamic>;
        _use(Index(json['index'] as String, json['tag'] as String?));
      } on FormatException {
        _index.deleteSync(); // it will be fetched again
      }
    }
    _look();
    notifyListeners();
  }

  void _look() {
    _held.clear();
    final files = _packages.listSync().whereType<File>().toList()..sort((a, b) => a.lastModifiedSync().compareTo(b.lastModifiedSync()));
    for (final file in files) {
      final match = RegExp(r'^([A-Z0-9]{3})-([0-9a-f]{12})\.sqlite$').firstMatch(file.uri.pathSegments.last);
      if (match != null) _held[match[1]!] = match[2]!; // the newest wins
    }
  }

  /// Deletes stations no longer ticked and old partial downloads. Only run as the app starts, so a station
  /// unticked by mistake can be ticked again without downloading it.
  void tidy() {
    for (final file in _packages.listSync().whereType<File>()) {
      final name = file.uri.pathSegments.last, crs = name.split('-').first;
      final current = name.endsWith('.sqlite') ? _held[crs] : index?.packages[crs]?.hash;
      if (!chosen.contains(crs) || !name.startsWith('$crs-$current.')) file.deleteSync();
    }
    _held.removeWhere((crs, _) => !chosen.contains(crs));
  }

  void _use(Index fresh) {
    needsNewApp = fresh.format > _format;
    if (!needsNewApp) index = fresh;
  }

  void _save(File file, Object json) => File('${file.path}.part')
    ..writeAsStringSync(jsonEncode(json), flush: true)
    ..renameSync(file.path);

  void _saveSettings() => _save(_settings, {'stations': chosen, 'mobileData': mobileData});

  /// The station's file, or null if it isn't on the phone.
  String? path(String crs) => _held.containsKey(crs) && chosen.contains(crs) ? '${_packages.path}/$crs-${_held[crs]}.sqlite' : null;

  Holding holding(String crs) {
    final has = _held.containsKey(crs);
    if (_progress.containsKey(crs) || _queue.contains(crs)) return has ? Holding.updating : Holding.downloading;
    if (has) return Holding.ready;
    if (_errors.containsKey(crs)) return Holding.failed;
    return index != null && !index!.packages.containsKey(crs) ? Holding.noTrains : Holding.waiting;
  }

  double? progress(String crs) => _progress[crs];
  String? error(String crs) => _errors[crs];

  /// Ticked stations with a newer version on the server, or not on the phone yet.
  List<String> get outstanding => [
        for (final crs in chosen)
          if (index?.packages[crs] case final entry? when entry.hash != _held[crs]) crs,
      ];

  /// Outstanding stations that nothing is fetching.
  List<String> get idle => [for (final crs in outstanding) if (!_progress.containsKey(crs) && !_queue.contains(crs)) crs];
  int downloadSize(Iterable<String> stations) => stations.fold(0, (sum, crs) => sum + (index?.packages[crs]?.download ?? 0));

  /// A line about the timetable's age, when it matters.
  String? get warning {
    final i = index;
    if (needsNewApp) return 'Update the app to get newer timetables.';
    if (i == null || !chosen.any(_held.containsKey)) return null;
    final now = today();
    if (now.isAfter(i.last)) return 'The timetable on this phone ended on ${shortDate(i.last)}. Connect to get a new one.';
    if (i.last.difference(now).inDays < 14) return 'The timetable on this phone ends on ${shortDate(i.last)}. Connect to get a new one.';
    if (now.difference(i.built).inDays > 45) return 'This timetable is from ${shortDate(i.built)}, so it may be out of date. Connect to check for a newer one.';
    return null;
  }

  Future<void> choose(String crs, bool wanted) async {
    if (wanted == chosen.contains(crs)) return;
    if (wanted) {
      chosen.add(crs);
    } else {
      chosen.remove(crs);
      _queue.remove(crs);
      _errors.remove(crs);
    }
    _saveSettings();
    notifyListeners();
    if (wanted) await refresh();
  }

  Future<void> allowMobileData(bool allowed) async {
    mobileData = allowed;
    _saveSettings();
    notifyListeners();
    if (allowed) await refresh();
  }

  /// Checks for a newer index, at most hourly unless [force], then downloads what's needed if the network is
  /// free to use. The index is about 100 KB, and usually nothing as it hasn't changed.
  Future<void> refresh({bool force = false}) async {
    if (checking) return;
    final recent = _checked != null && DateTime.now().difference(_checked!) < const Duration(hours: 1);
    if (force || index == null || !recent) await check();
    if (outstanding.isNotEmpty && (mobileData || await onFreeNetwork())) await download(idle);
  }

  Future<void> check() async {
    checking = true;
    checkError = null;
    notifyListeners();
    try {
      final found = await source.index(needsNewApp ? null : index?.tag);
      if (found case (final text, final tag)) {
        final fresh = Index(text, tag);
        _use(fresh);
        if (!needsNewApp) _save(_index, {'index': text, 'tag': tag});
      }
      _checked = DateTime.now();
    } on DownloadFailed catch (e) {
      checkError = e.reason;
    } on FormatException {
      checkError = 'The server sent something unexpected';
    } on TypeError {
      checkError = 'The server sent something unexpected';
    } finally {
      checking = false;
      notifyListeners();
    }
  }

  /// Downloads stations, two at a time.
  Future<void> download(Iterable<String> stations) async {
    for (final crs in stations.toList()) {
      if (_queue.contains(crs) || _progress.containsKey(crs)) continue;
      _errors.remove(crs);
      _queue.add(crs);
    }
    notifyListeners();
    final jobs = <Future<void>>[];
    while (_workers < 2 && _queue.isNotEmpty) {
      jobs.add(_work()); // takes one from the queue before it first waits
    }
    await Future.wait(jobs);
  }

  Future<void> _work() async {
    _workers++;
    try {
      while (_queue.isNotEmpty) {
        final crs = _queue.removeFirst();
        _progress[crs] = 0;
        notifyListeners();
        try {
          await _fetch(crs);
        } on DownloadFailed catch (e) {
          _errors[crs] = e.reason;
        } on FileSystemException {
          _errors[crs] = 'The phone may be out of space';
        } finally {
          _progress.remove(crs);
          notifyListeners();
        }
      }
    } finally {
      _workers--;
    }
  }

  Future<void> _fetch(String crs) async {
    final entry = index?.packages[crs];
    if (entry == null) return;
    final name = '$crs-${entry.hash}', part = File('${_packages.path}/$name.part'), done = File('${_packages.path}/$name.sqlite');
    if (!done.existsSync()) {
      var shown = 0;
      await source.fetch('$name.sqlite.gz', entry.download, part, (bytes) {
        final percent = 100 * bytes ~/ entry.download;
        if (percent == shown) return;
        shown = percent;
        _progress[crs] = percent / 100;
        notifyListeners();
      });
      final good = await _unpackApart(part.path, done.path, entry);
      if (part.existsSync()) part.deleteSync();
      if (!good) throw const DownloadFailed('The file was damaged');
    }
    _held[crs] = entry.hash;
    for (final old in _packages.listSync().whereType<File>()) {
      final file = old.uri.pathSegments.last;
      if (file.startsWith('$crs-') && file != '$name.sqlite') old.deleteSync();
    }
  }

  /// Static, so that nothing but these three values is sent to the other isolate.
  static Future<bool> _unpackApart(String from, String to, Entry entry) => Isolate.run(() => _unpack(from, to, entry));

  /// Unpacks a download, putting it in place only if its contents are what the index promised.
  static bool _unpack(String from, String to, Entry entry) {
    final List<int> content;
    try {
      content = gzip.decode(File(from).readAsBytesSync());
    } on FormatException {
      return false;
    }
    if (content.length != entry.size || !sha256.convert(content).toString().startsWith(entry.hash)) return false;
    File('$to.new')
      ..writeAsBytesSync(content, flush: true)
      ..renameSync(to);
    return true;
  }
}
