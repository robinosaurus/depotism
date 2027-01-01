import 'package:material_ui/material_ui.dart';

import 'board.dart';
import 'clock.dart';
import 'look.dart';
import 'stations.dart';
import 'store.dart';
import 'trains.dart';

/// Every stop of one train, with the platform at each.
class TrainPage extends StatefulWidget {
  const TrainPage({super.key, required this.store, required this.stations, required this.crs, required this.uid, required this.started, required this.seq, this.now});
  final Store store;
  final Stations stations;

  /// The station whose download has this train, and the stop the person came from.
  final String crs;
  final String uid;
  final DateTime started;
  final int seq;

  /// The time in Britain, for tests.
  final DateTime Function()? now;

  @override
  State<TrainPage> createState() => _TrainPageState();
}

class _TrainPageState extends State<TrainPage> {
  late final Future<Train?> _train = _find();

  Future<Train?> _find() async {
    final path = widget.store.path(widget.crs);
    return path == null ? null : train(path, widget.uid, widget.started);
  }

  @override
  Widget build(BuildContext context) => FutureBuilder(
        future: _train,
        builder: (context, found) {
          final train = found.data;
          return Scaffold(
            appBar: AppBar(title: Text(train == null ? 'Train' : '${clock(train.calls.first.dep ?? train.calls.first.arr!)} to ${train.calls.last.name}')),
            bottomNavigationBar: const NotLiveBanner(),
            body: SafeArea(
              child: found.connectionState != ConnectionState.done
                  ? const Center(child: CircularProgressIndicator())
                  : train == null
                      ? const Note('This train couldn’t be read. Go back and choose it again.')
                      : _stops(context, train),
            ),
          );
        },
      );

  /// Whether the train starts today, or started yesterday and runs past midnight.
  bool _runsNow(Train train) {
    final today = dateOf(widget.now?.call() ?? ukTime(DateTime.now()));
    return widget.started == today || widget.started == addDays(today, -1) && train.calls.last.nextDay;
  }

  Widget _stops(BuildContext context, Train train) {
    // The length is shown where the train starts, and wherever it changes.
    final lengthAt = <int>{};
    String? shown;
    for (final call in train.calls) {
      final length = call.dep == null ? null : call.odds.length;
      if (length == null) continue;
      if (length.sizes.join('/') != shown) lengthAt.add(call.seq);
      shown = length.sizes.join('/');
    }
    return ListView(children: [
      Padding(
        padding: const EdgeInsets.fromLTRB(16, 18, 16, 0),
        child: Text('${train.calls.first.name} to ${train.calls.last.name}', style: const TextStyle(fontSize: 26, height: 1.15, letterSpacing: -.3, fontWeight: FontWeight.w700)),
      ),
      Padding(
        padding: const EdgeInsets.fromLTRB(16, 8, 16, 0),
        child: Text('${longDate(widget.started)}, ${train.operator}${train.mode == 'train' ? '' : ', ${train.mode}'}', style: const TextStyle(fontSize: 17, height: 1.4)),
      ),
      NotLive(train: _runsNow(train) ? (widget.uid, widget.started) : null),
      Divider(color: context.colours.ink, thickness: 2, height: 2),
      for (final call in train.calls) _stop(context, call, lengthAt.contains(call.seq)),
      const SizedBox(height: 24),
    ]);
  }

  Widget _stop(BuildContext context, Call call, bool length) {
    final time = (call.dep ?? call.arr)!, day = addDays(widget.started, call.nextDay ? 1 : 0);
    final arrives = call.dep == null ? 'Arrives' : call.arr != null && call.arr != call.dep ? 'Arrives ${clock(call.arr!)}' : null;
    final here = call.seq == widget.seq, saved = call.crs != null && !here && widget.store.path(call.crs!) != null;
    return BoardRow(
      time: clock(time),
      place: call.name,
      details: [?arrives, if (call.nextDay) 'Next day'],
      odds: call.odds,
      length: length,
      here: here,
      onTap: saved ? () => Navigator.push(context, MaterialPageRoute<void>(builder: (_) => Board(store: widget.store, stations: widget.stations, crs: call.crs!, at: (day, time)))) : null,
    );
  }
}
