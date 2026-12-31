/// Fetching the files that station-downloads/packages.py makes.
library;

import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'dart:typed_data';

import 'package:flutter/services.dart';

/// Where the downloads are. To use another server, build with
/// --dart-define=DEPOTISM_DOWNLOADS=https://example.com/downloads/
/// With the word sample instead, the app uses the files in assets/sample and needs no server.
const downloadsAddress = String.fromEnvironment('DEPOTISM_DOWNLOADS', defaultValue: 'https://depotism.com/downloads/');
const usingSample = downloadsAddress == 'sample';

class DownloadFailed implements Exception {
  const DownloadFailed(this.reason);
  final String reason;
  @override
  String toString() => reason;
}

abstract class Source {
  factory Source() => usingSample ? SampleSource() : HttpSource(Uri.parse(downloadsAddress));

  /// The index and its tag, or null if it hasn't changed since the one with [tag].
  Future<(String, String?)?> index(String? tag);

  /// Saves a file of [size] bytes, carrying on from what [to] already holds.
  Future<void> fetch(String name, int size, File to, void Function(int bytes) progress);
}

class HttpSource implements Source {
  HttpSource(this.base, {this.busyWait = const Duration(seconds: 10)});
  final Uri base;

  /// How long to wait when the server is busy and doesn't say.
  final Duration busyWait;

  static const _patience = Duration(seconds: 30);
  static const _tries = 4;

  /// Sends a request, waiting and trying again while the server says it's busy.
  Future<T> _get<T>(String path, Map<String, String> headers, bool unzip, Future<T> Function(HttpClientResponse) use) async {
    final client = HttpClient()
      ..connectionTimeout = _patience
      ..userAgent = 'Depotism app'
      ..autoUncompress = unzip;
    try {
      for (var attempt = 1;; attempt++) {
        final request = await client.getUrl(base.resolve(path)).timeout(_patience);
        headers.forEach(request.headers.set);
        final response = await request.close().timeout(_patience);
        if (response.statusCode != HttpStatus.serviceUnavailable) return await use(response);
        await response.drain<void>();
        if (attempt == _tries) throw const DownloadFailed('The server is busy');
        final wait = int.tryParse(response.headers.value('retry-after') ?? '');
        await Future<void>.delayed(wait == null ? busyWait : Duration(seconds: wait.clamp(1, 60)));
      }
    } on DownloadFailed {
      rethrow;
    } on TimeoutException {
      throw const DownloadFailed('The connection stopped');
    } on IOException {
      throw const DownloadFailed('No connection');
    } finally {
      client.close(force: true);
    }
  }

  @override
  Future<(String, String?)?> index(String? tag) => _get('index.json', {'if-none-match': ?tag}, true, (response) async {
        if (response.statusCode == HttpStatus.notModified) return null;
        if (response.statusCode != HttpStatus.ok) throw DownloadFailed('The server answered ${response.statusCode}');
        final bytes = await response.timeout(_patience).fold(BytesBuilder(), (all, part) => all..add(part));
        return (utf8.decode(bytes.takeBytes()), response.headers.value('etag'));
      });

  @override
  Future<void> fetch(String name, int size, File to, void Function(int bytes) progress) async {
    var have = to.existsSync() ? to.lengthSync() : 0;
    if (have > size) {
      to.deleteSync();
      have = 0;
    }
    if (have == size) return;
    await _get('files/$name', {if (have > 0) 'range': 'bytes=$have-'}, false, (response) async {
      final resumed = response.statusCode == HttpStatus.partialContent &&
          (response.headers.value('content-range') ?? '').startsWith('bytes $have-');
      if (!resumed && response.statusCode != HttpStatus.ok) throw DownloadFailed('The server answered ${response.statusCode}');
      if (!resumed) have = 0;
      final file = to.openSync(mode: resumed ? FileMode.append : FileMode.write);
      try {
        await for (final part in response.timeout(_patience)) {
          file.writeFromSync(part);
          have += part.length;
          if (have > size) throw const DownloadFailed('The file was damaged');
          progress(have);
        }
      } finally {
        file.closeSync();
      }
      if (have != size) throw const DownloadFailed('The connection stopped');
    });
  }
}

/// The three stations in assets/sample, for trying the app before the server is ready.
class SampleSource implements Source {
  @override
  Future<(String, String?)?> index(String? tag) async => (await rootBundle.loadString('assets/sample/index.json'), null);

  @override
  Future<void> fetch(String name, int size, File to, void Function(int bytes) progress) async {
    final data = await rootBundle.load('assets/sample/files/$name');
    to.writeAsBytesSync(data.buffer.asUint8List(data.offsetInBytes, data.lengthInBytes));
    progress(size);
  }
}
