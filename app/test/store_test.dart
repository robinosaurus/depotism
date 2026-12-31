import 'dart:io';

import 'package:depotism/clock.dart';
import 'package:depotism/downloads.dart';
import 'package:depotism/store.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package.dart';

/// A server like the website's downloads, with switches to make it misbehave.
class FakeServer {
  late HttpServer _server;
  String index = indexJson({}), tag = '"1"';
  final files = <String, List<int>>{};
  final seen = <String>[];
  int busy = 0;
  int? cutAfter;

  Uri get address => Uri.parse('http://127.0.0.1:${_server.port}/downloads/');

  Future<void> start() async {
    _server = await HttpServer.bind('127.0.0.1', 0);
    _server.listen((request) async {
      final response = request.response, range = request.headers.value('range');
      seen.add('${request.uri.path.split('/').last}${range == null ? '' : ' $range'}');
      if (busy > 0) {
        busy--;
        response.statusCode = 503;
        response.headers.set('retry-after', '1');
      } else if (request.uri.path == '/downloads/index.json') {
        if (request.headers.value('if-none-match') == tag) {
          response.statusCode = 304;
        } else {
          response.headers.set('etag', tag);
          response.write(index);
        }
      } else if (files[request.uri.path.split('/').last] case final body?) {
        final start = range == null ? 0 : int.parse(RegExp(r'\d+').stringMatch(range)!);
        if (start > 0) {
          response.statusCode = 206;
          response.headers.set('content-range', 'bytes $start-${body.length - 1}/${body.length}');
        }
        if (cutAfter case final cut?) {
          cutAfter = null;
          final socket = await response.detachSocket(writeHeaders: false);
          socket.write('HTTP/1.1 200 OK\r\nContent-Length: ${body.length}\r\n\r\n');
          socket.add(body.sublist(0, cut));
          await socket.flush();
          await socket.close();
          return;
        }
        response.add(body.sublist(start));
      } else {
        response.statusCode = 404;
      }
      await response.close();
    });
  }

  Future<void> stop() => _server.close(force: true);
}

void main() {
  late Directory folder;
  late FakeServer server;
  late Store store;
  var wifi = true;

  Store open() => Store(Directory('${folder.path}/app'), HttpSource(server.address), onFreeNetwork: () async => wifi, today: () => parseDate('2027-01-13'))..load();
  List<String> held() => [for (final f in Directory('${folder.path}/app/packages').listSync()) f.uri.pathSegments.last]..sort();

  /// Puts a version of a station on the server and gives its hash.
  String publish(String crs, {String extra = ''}) {
    final path = '${folder.path}/made.sqlite';
    if (File(path).existsSync()) File(path).deleteSync();
    makePackage(path, extra: extra);
    final (entry, small) = packed(path);
    server
      ..files['$crs-${entry[0]}.sqlite.gz'] = small
      ..index = indexJson({crs: entry})
      ..tag = '"${entry[0]}"';
    return entry[0] as String;
  }

  setUp(() async {
    wifi = true;
    folder = Directory.systemTemp.createTempSync('depotism');
    server = FakeServer();
    await server.start();
    store = open();
  });
  tearDown(() async {
    await server.stop();
    folder.deleteSync(recursive: true);
  });

  test('ticking a station downloads it, and it is still there next time', () async {
    final hash = publish('AAA');
    await store.choose('AAA', true);
    expect(store.holding('AAA'), Holding.ready);
    expect(held(), ['AAA-$hash.sqlite']);
    final again = open()..tidy();
    expect(again.path('AAA'), endsWith('AAA-$hash.sqlite'));
    expect(again.index!.built, parseDate('2027-01-10'));
  });

  test('on mobile data it waits until told', () async {
    publish('AAA');
    wifi = false;
    await store.choose('AAA', true);
    expect(store.holding('AAA'), Holding.waiting);
    expect(store.idle, ['AAA']);
    await store.download(store.idle);
    expect(store.holding('AAA'), Holding.ready);
  });

  test('allowing mobile data starts what was waiting', () async {
    publish('AAA');
    wifi = false;
    await store.choose('AAA', true);
    await store.allowMobileData(true);
    expect(store.holding('AAA'), Holding.ready);
  });

  test('an interrupted download carries on from where it stopped', () async {
    final hash = publish('AAA');
    server.cutAfter = 100;
    await store.choose('AAA', true);
    expect(store.holding('AAA'), Holding.failed);
    expect(held(), ['AAA-$hash.part']);
    await store.download(store.idle);
    expect(store.holding('AAA'), Holding.ready);
    expect(server.seen.last, 'AAA-$hash.sqlite.gz bytes=100-');
  });

  test('waits when the server is busy', () async {
    publish('AAA');
    server.busy = 1;
    await store.choose('AAA', true);
    expect(store.holding('AAA'), Holding.ready);
  });

  test('a failed or damaged update keeps the old version', () async {
    final old = publish('AAA');
    await store.choose('AAA', true);
    final hash = publish('AAA', extra: ', lengths TEXT'), name = 'AAA-$hash.sqlite.gz', good = server.files[name]!;
    server.files[name] = [...good]..[good.length ~/ 2] ^= 255;
    await store.refresh(force: true);
    expect(store.path('AAA'), endsWith('AAA-$old.sqlite'));
    expect(store.holding('AAA'), Holding.ready);
    expect(store.outstanding, ['AAA']);
    server.files[name] = good;
    await store.refresh(force: true);
    expect(held(), ['AAA-$hash.sqlite']);
  });

  test('nothing is fetched twice when nothing has changed', () async {
    publish('AAA');
    await store.choose('AAA', true);
    server.seen.clear();
    await store.refresh(force: true);
    expect(server.seen, ['index.json']);
    expect(store.checkError, isNull);
  });

  test('an unticked station can be ticked again without downloading, until the app restarts', () async {
    publish('AAA');
    await store.choose('AAA', true);
    server.seen.clear();
    await store.choose('AAA', false);
    expect(store.path('AAA'), isNull);
    await store.choose('AAA', true);
    expect(store.holding('AAA'), Holding.ready);
    expect(server.seen, isEmpty);
    await store.choose('AAA', false);
    open().tidy();
    expect(held(), isEmpty);
  });

  test('works offline, and says so when there is nothing yet', () async {
    await server.stop();
    await store.choose('AAA', true);
    expect(store.holding('AAA'), Holding.waiting);
    expect(store.index, isNull);
    expect(store.checkError, 'No connection');
  });

  test('a newer layout asks for a newer app and keeps the timetable', () async {
    final hash = publish('AAA');
    await store.choose('AAA', true);
    server
      ..index = indexJson({}, format: 2)
      ..tag = '"new"';
    await store.refresh(force: true);
    expect(store.warning, contains('Update the app'));
    expect(store.path('AAA'), endsWith('AAA-$hash.sqlite'));
  });

  test('warns when the timetable is old or ending', () async {
    publish('AAA');
    await store.choose('AAA', true);
    expect(store.warning, isNull);
    for (final (built, last, words) in [('2026-11-01', '2027-12-11', 'may be out of date'), ('2027-01-10', '2027-01-20', 'ends on 20 Jan 2027'), ('2027-01-10', '2027-01-12', 'ended on 12 Jan 2027')]) {
      server
        ..index = indexJson({}, built: built, last: last)
        ..tag = '"$built$last"';
      await store.refresh(force: true);
      expect(store.warning, contains(words));
    }
  });
}
