import 'dart:io';

import 'package:depotism/board.dart';
import 'package:depotism/clock.dart';
import 'package:depotism/downloads.dart';
import 'package:depotism/look.dart';
import 'package:depotism/main.dart';
import 'package:depotism/stations.dart';
import 'package:depotism/store.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

import 'package.dart';

class FakeSource implements Source {
  FakeSource(String path) {
    final (entry, small) = packed(path);
    _file = small;
    _index = indexJson({'AAA': entry});
  }
  late final List<int> _file;
  late final String _index;

  @override
  Future<(String, String?)?> index(String? tag) async => (_index, null);
  @override
  Future<void> fetch(String name, int size, File to, void Function(int) progress) async => to.writeAsBytesSync(_file);
}

/// Lets the work in other isolates finish, then draws the result.
Future<void> settle(WidgetTester tester) async {
  for (var n = 0; n < 12; n++) {
    await tester.runAsync(() => Future<void>.delayed(const Duration(milliseconds: 25)));
    await tester.pump(const Duration(milliseconds: 100));
  }
}

void main() {
  late Directory folder;
  late Store store;
  final stations = Stations([Station('AAA', 'Aytown'), Station('BBB', 'Beeford'), Station('CCC', 'Ceeham')]);

  setUp(() {
    folder = Directory.systemTemp.createTempSync('depotism');
    makePackage('${folder.path}/made.sqlite');
    store = Store(folder, FakeSource('${folder.path}/made.sqlite'), today: () => parseDate('2027-01-12'))..load();
  });
  tearDown(() => folder.deleteSync(recursive: true));

  testWidgets('choose a station by searching, and it is downloaded', (tester) async {
    await tester.pumpWidget(DepotismApp(store: store, stations: stations));
    await settle(tester);
    await tester.tap(find.text('Choose stations'));
    await settle(tester);
    await tester.enterText(find.byType(TextField), 'aytwon');
    await tester.pump();
    expect(find.byType(CheckboxListTile), findsOneWidget);
    await tester.tap(find.text('Aytown'));
    await settle(tester);
    expect(find.text('On your phone'), findsOneWidget);
    expect(store.path('AAA'), isNotNull);
  });

  for (final scale in [1.0, 2.0]) {
    testWidgets('departures, then a whole train, with text at $scale', (tester) async {
      tester.view
        ..physicalSize = const Size(360, 4000)
        ..devicePixelRatio = 1;
      tester.platformDispatcher.textScaleFactorTestValue = scale;
      addTearDown(tester.view.reset);
      addTearDown(tester.platformDispatcher.clearAllTestValues);
      await tester.runAsync(() => store.choose('AAA', true));
      await tester.pumpWidget(MaterialApp(
        theme: theme(Brightness.light),
        home: Board(store: store, stations: stations, crs: 'AAA', now: () => DateTime.utc(2027, 1, 12, 9)),
      ));
      await settle(tester);
      expect(find.text('Usually leaves from platform 1 (70% of the time, 7 of 10 past journeys), which is also its timetabled platform.'), findsOneWidget);
      expect(find.text('Next most often: platform 2 (30% of the time, 3 of 10 past journeys).'), findsOneWidget);
      expect(find.text('Wednesday 13 January 2027'), findsOneWidget); // few trains are left today, so tomorrow's follow
      expect(find.text('Times and platforms are not live'), findsOneWidget);
      expect(find.text('Check live trains at National Rail'), findsOneWidget);
      await tester.tap(find.text('10:00'));
      await settle(tester);
      expect(find.text('Times and platforms are not live'), findsOneWidget);
      expect(find.text('Check this train live at Realtime Trains (needs signal)'), findsOneWidget);
      expect(find.text('Aytown to Ceeham'), findsOneWidget);
      expect(find.text('No data on past journeys. This station doesn’t show platforms until shortly before departure.'), findsOneWidget);
      expect(tester.takeException(), isNull);
    });
  }
}
