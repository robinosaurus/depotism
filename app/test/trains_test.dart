import 'dart:io';

import 'package:depotism/clock.dart';
import 'package:depotism/trains.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package.dart';

void main() {
  final folder = Directory.systemTemp.createTempSync('depotism');
  final path = '${folder.path}/AAA.sqlite';
  setUpAll(() => makePackage(path));
  tearDownAll(() => folder.deleteSync(recursive: true));

  final tuesday = parseDate('2027-01-12'), wednesday = parseDate('2027-01-13'), thursday = parseDate('2027-01-14');
  Future<List<String>> list(DateTime day, {bool arrivals = false, String? other}) async =>
      [for (final s in await services(path, day, arrivals: arrivals, other: other)) '${clock(s.time)} ${s.uid} ${s.place}'];

  test('departures, with trains that set off the evening before', () async {
    expect(await list(tuesday), ['00:12 T3 Beeford', '10:00 T1 Ceeham']);
    expect((await services(path, tuesday)).first.started, parseDate('2027-01-11'));
    expect(await list(parseDate('2027-01-11')), ['10:00 T1 Ceeham']); // nothing runs on Sunday
    expect(await list(parseDate('2027-01-16')), ['00:12 T3 Beeford']);
  });

  test('arrivals show where trains came from', () async {
    expect(await list(tuesday, arrivals: true), ['00:10 T3 Ceeham', '12:10 T2 Ceeham']);
  });

  test('a dated version replaces the regular one, and a cancelled train is left out', () async {
    final changed = (await services(path, wednesday)).last;
    expect(changed.time, 605);
    expect(changed.odds.platform.text, contains('has been changed to 2 for this date'));
    expect(await list(thursday), ['00:12 T3 Beeford']);
  });

  test('only trains that go on to a station, or came from it', () async {
    expect(await list(tuesday, other: 'CCC'), ['10:00 T1 Ceeham']);
    expect((await services(path, tuesday, other: 'CCC')).single.otherTime, 640);
    expect(await list(tuesday, arrivals: true, other: 'BBB'), isEmpty);
    expect((await services(path, tuesday, arrivals: true, other: 'CCC')).last.otherTime, 700);
    expect(await otherStations(path), [('BBB', 'Beeford'), ('CCC', 'Ceeham')]);
  });

  test('a whole train', () async {
    final t = (await train(path, 'T1', tuesday))!;
    expect(t.operator, 'Chiltern Railways');
    expect([for (final c in t.calls) c.odds.platform.platform], ['1', '', '2']); // Beeford hides its platforms
    final overnight = (await train(path, 'T3', tuesday))!;
    expect([for (final c in overnight.calls) c.nextDay], [false, true, true]);
    expect(await train(path, 'T1', thursday), isNull);
  });

  test('train lengths, when the download has them', () async {
    final other = '${folder.path}/lengths.sqlite';
    makePackage(other, extra: ', lengths TEXT');
    expect((await services(other, tuesday)).last.odds.length, isNull);
    expect((await services(path, tuesday)).last.odds.lengths, isNull);
  });
}
