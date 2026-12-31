import 'package:material_ui/material_ui.dart';

import 'about.dart';
import 'board.dart';
import 'choose.dart';
import 'clock.dart';
import 'downloads.dart';
import 'look.dart';
import 'stations.dart';
import 'store.dart';

/// The person's stations.
class Home extends StatelessWidget {
  const Home({super.key, required this.store, required this.stations});
  final Store store;
  final Stations stations;

  void _go(BuildContext context, Widget page) => Navigator.push(context, MaterialPageRoute<void>(builder: (_) => page));

  @override
  Widget build(BuildContext context) => ListenableBuilder(
        listenable: store,
        builder: (context, _) {
          final chosen = store.chosen;
          return Scaffold(
            appBar: AppBar(
              title: Row(children: [
                Container(
                  width: 32, height: 32, alignment: Alignment.center,
                  decoration: BoxDecoration(color: yellow, borderRadius: BorderRadius.circular(5)),
                  child: const Text('D', style: TextStyle(fontSize: 23, height: 1, fontWeight: FontWeight.w700, color: deep)),
                ),
                const SizedBox(width: 10),
                const Text('Depotism'),
              ]),
              actions: [IconButton(tooltip: 'About and settings', icon: const Icon(Icons.info_outline), onPressed: () => _go(context, About(store: store)))],
            ),
            body: SafeArea(child: chosen.isEmpty ? _welcome(context) : _list(context)),
          );
        },
      );

  Widget _welcome(BuildContext context) => ListView(padding: const EdgeInsets.all(20), children: [
        const SizedBox(height: 12),
        const Text('Which platform will your train use?', style: TextStyle(fontSize: 34, height: 1.08, letterSpacing: -.6, fontWeight: FontWeight.w700)),
        const SizedBox(height: 14),
        const Text('Choose your stations, and every train in and out is kept on your phone, with the platform each one usually uses. After that it works without signal.',
            style: TextStyle(fontSize: 18, height: 1.45)),
        const SizedBox(height: 22),
        FilledButton(onPressed: () => _go(context, Choose(store: store, stations: stations)), child: const Text('Choose stations')),
      ]);

  Widget _list(BuildContext context) {
    final idle = store.idle, warning = store.warning;
    final updates = idle.where((crs) => store.path(crs) != null).length;
    return ListView(children: [
      if (usingSample) const Note('Test version, with Marylebone, Oxford and Clapham Junction only. Past journeys cover 16 to 22 December 2026.'),
      if (warning != null) Note(warning, action: store.needsNewApp || idle.isNotEmpty ? null : 'Check now', onAction: store.checking ? null : () => store.refresh(force: true)),
      if (idle.isNotEmpty)
        Note(
          updates == idle.length
              ? 'A newer timetable is available for ${updates == 1 ? stations.name(idle.first) : '$updates stations'}. It downloads when you’re on Wi-Fi.'
              : '${idle.length == 1 ? '${stations.name(idle.first)} is' : '${idle.length} stations are'} waiting to download.',
          action: 'Download now, ${fileSize(store.downloadSize(idle))}',
          onAction: () => store.download(idle),
        )
      else if (store.index == null && !store.checking)
        Note('Connect to the internet once to download your stations.', action: 'Try again', onAction: () => store.refresh(force: true)),
      for (final crs in store.chosen) StationTile(store: store, crs: crs, name: stations.name(crs), onTap: store.path(crs) == null ? null : () => _go(context, Board(store: store, stations: stations, crs: crs))),
      Padding(
        padding: const EdgeInsets.all(16),
        child: Align(alignment: Alignment.centerLeft, child: FilledButton(onPressed: () => _go(context, Choose(store: store, stations: stations)), child: const Text('Add or remove stations'))),
      ),
      if (store.index case final index?)
        Padding(padding: const EdgeInsets.symmetric(horizontal: 16), child: Text('Timetable from ${shortDate(index.built)}.', style: context.small)),
      const SizedBox(height: 24),
    ]);
  }
}

class StationTile extends StatelessWidget {
  const StationTile({super.key, required this.store, required this.crs, required this.name, this.onTap});
  final Store store;
  final String crs, name;
  final VoidCallback? onTap;

  @override
  Widget build(BuildContext context) {
    final c = context.colours;
    return InkWell(
      onTap: onTap,
      child: Container(
        constraints: const BoxConstraints(minHeight: 68),
        padding: const EdgeInsets.fromLTRB(16, 12, 12, 12),
        decoration: BoxDecoration(border: Border(bottom: BorderSide(color: c.line))),
        child: Row(children: [
          Expanded(
            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Text(name, style: TextStyle(fontSize: 20, height: 1.3, fontWeight: FontWeight.w600, color: onTap == null ? c.soft : c.link)),
              if (store.holding(crs) != Holding.ready) Status(store: store, crs: crs),
            ]),
          ),
          Text(crs, style: TextStyle(fontSize: 16, color: c.soft)),
          if (onTap != null) Icon(Icons.chevron_right, color: c.soft),
        ]),
      ),
    );
  }
}

/// How a station's download is going.
class Status extends StatelessWidget {
  const Status({super.key, required this.store, required this.crs});
  final Store store;
  final String crs;

  @override
  Widget build(BuildContext context) {
    final progress = store.progress(crs), percent = ((progress ?? 0) * 100).round();
    final text = switch (store.holding(crs)) {
      Holding.ready => 'On your phone',
      Holding.updating => progress == null ? 'Update queued' : 'Updating, $percent%',
      Holding.downloading => progress == null ? 'Queued' : 'Downloading, $percent%',
      Holding.waiting => 'Waiting to download',
      Holding.failed => '${store.error(crs)}. Not downloaded yet.',
      Holding.noTrains => usingSample ? 'Not in this test version' : 'No trains in the timetable',
    };
    return Padding(
      padding: const EdgeInsets.only(top: 2),
      child: Text(text, style: context.small.copyWith(color: store.holding(crs) == Holding.failed ? context.colours.warn : null, fontFeatures: figures)),
    );
  }
}
