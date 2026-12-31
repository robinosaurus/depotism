import 'package:connectivity_plus/connectivity_plus.dart';
import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';
import 'package:path_provider/path_provider.dart';
import 'package:workmanager/workmanager.dart';

import 'downloads.dart';
import 'home.dart';
import 'look.dart';
import 'stations.dart';
import 'store.dart';

Future<bool> _onFreeNetwork() async {
  final networks = await Connectivity().checkConnectivity();
  return networks.contains(ConnectivityResult.wifi) || networks.contains(ConnectivityResult.ethernet);
}

Future<Store> _openStore() async => Store(await getApplicationSupportDirectory(), Source(), onFreeNetwork: _onFreeNetwork)..load();

/// Android runs this about once a day, whether or not the app is open.
@pragma('vm:entry-point')
void backgroundUpdate() => Workmanager().executeTask((_, _) async {
      WidgetsFlutterBinding.ensureInitialized();
      final store = await _openStore();
      if (store.chosen.isNotEmpty) await store.refresh(force: true);
      return true; // a failure waits for tomorrow, or for the app to be opened
    });

Future<void> _scheduleUpdates(bool mobileData) => Workmanager().registerPeriodicTask(
      'update', 'update',
      frequency: const Duration(days: 1),
      constraints: Constraints(networkType: mobileData ? NetworkType.connected : NetworkType.unmetered, requiresBatteryNotLow: true),
      existingWorkPolicy: ExistingPeriodicWorkPolicy.update,
    );

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  final store = await _openStore();
  store.tidy();
  final stations = Stations.parse(await rootBundle.loadString('assets/stations.json'));
  runApp(DepotismApp(store: store, stations: stations));

  if (!usingSample) {
    await Workmanager().initialize(backgroundUpdate);
    await _scheduleUpdates(store.mobileData);
    var allowed = store.mobileData;
    store.addListener(() {
      if (store.mobileData != allowed) _scheduleUpdates(allowed = store.mobileData);
    });
  }
}

class DepotismApp extends StatefulWidget {
  const DepotismApp({super.key, required this.store, required this.stations});
  final Store store;
  final Stations stations;
  @override
  State<DepotismApp> createState() => _DepotismAppState();
}

class _DepotismAppState extends State<DepotismApp> {
  late final AppLifecycleListener _life;

  @override
  void initState() {
    super.initState();
    widget.store.refresh();
    _life = AppLifecycleListener(onResume: () {
      widget.store.load();
      widget.store.refresh();
    });
  }

  @override
  void dispose() {
    _life.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => MaterialApp(
        title: 'Depotism',
        debugShowCheckedModeBanner: false,
        theme: theme(Brightness.light),
        darkTheme: theme(Brightness.dark),
        home: Home(store: widget.store, stations: widget.stations),
      );
}
