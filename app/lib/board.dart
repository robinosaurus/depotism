import 'dart:math';

import 'package:material_ui/material_ui.dart';

import 'clock.dart';
import 'look.dart';
import 'stations.dart';
import 'store.dart';
import 'train_page.dart';
import 'trains.dart';

/// Trains from or to a station, from now or from a chosen time.
class Board extends StatefulWidget {
  const Board({super.key, required this.store, required this.stations, required this.crs, this.at, this.now});
  final Store store;
  final Stations stations;
  final String crs;

  /// A date and time to start from instead of now.
  final (DateTime, int)? at;

  /// The time in Britain, for tests.
  final DateTime Function()? now;

  @override
  State<Board> createState() => _BoardState();
}

class _BoardState extends State<Board> {
  late DateTime _day;
  late int _time;
  bool _now = true, _arrivals = false;
  (String, String)? _other; // the code and name of a station the trains must also call at
  late Future<List<Service>> _trains;
  late final AppLifecycleListener _life;

  DateTime _ukNow() => widget.now?.call() ?? ukTime(DateTime.now());

  @override
  void initState() {
    super.initState();
    if (widget.at case (final day, final time)) {
      _start(day, time);
    } else {
      _setNow();
    }
    _load();
    _life = AppLifecycleListener(onResume: () {
      if (_now) _change(_setNow);
    });
  }

  @override
  void dispose() {
    _life.dispose();
    super.dispose();
  }

  void _setNow() {
    final now = _ukNow();
    _start(dateOf(now), minutesOf(now), now: true);
  }

  void _start(DateTime day, int time, {bool now = false}) {
    _day = day;
    _time = time;
    _now = now;
  }

  void _load() => _trains = _find();
  void _change(VoidCallback change) => setState(() {
        change();
        _load();
      });

  /// The rest of the day's trains, and the next day's too if few are left.
  Future<List<Service>> _find() async {
    final path = widget.store.path(widget.crs);
    if (path == null) return const [];
    final (day, time, arrivals, other) = (_day, _time, _arrivals, _other?.$1);
    final found = (await services(path, day, arrivals: arrivals, other: other)).where((s) => s.time >= time).toList();
    if (found.length < 10) found.addAll(await services(path, addDays(day, 1), arrivals: arrivals, other: other));
    return found;
  }

  DateTime get _first => widget.store.index?.first ?? _day;
  DateTime get _last => widget.store.index?.last ?? _day;

  void _earlier() => _change(() => _time == 0 ? _start(addDays(_day, -1), 23 * 60) : _start(_day, max(0, _time - 60)));

  Future<void> _pickDate() async {
    final (first, last) = (_day.isBefore(_first) ? _day : _first, _day.isAfter(_last) ? _day : _last);
    final day = await showDatePicker(context: context, initialDate: _day, firstDate: first, lastDate: last);
    if (day != null && mounted) _change(() => _start(dateOf(day), _time));
  }

  Future<void> _pickTime() async {
    final time = await showTimePicker(
      context: context,
      initialTime: TimeOfDay(hour: _time ~/ 60, minute: _time % 60),
      builder: (context, child) => MediaQuery(data: MediaQuery.of(context).copyWith(alwaysUse24HourFormat: true), child: child!),
    );
    if (time != null && mounted) _change(() => _start(_day, time.hour * 60 + time.minute));
  }

  Future<void> _pickOther() async {
    final path = widget.store.path(widget.crs);
    if (path == null) return;
    final all = Stations([for (final (crs, name) in await otherStations(path)) Station(crs, name)]);
    if (!mounted) return;
    final found = await showModalBottomSheet<Station>(context: context, isScrollControlled: true, useSafeArea: true, builder: (_) => _PickStation(all));
    if (found != null && mounted) _change(() => _other = (found.crs, found.name));
  }

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: Text(widget.stations.name(widget.crs))),
        bottomNavigationBar: const NotLiveBanner(),
        body: SafeArea(child: Column(children: [_finder(context), Expanded(child: _board(context))])),
      );

  Widget _finder(BuildContext context) => Container(
        width: double.infinity,
        color: context.colours.blue,
        padding: const EdgeInsets.fromLTRB(16, 0, 16, 12),
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Row(children: [
            Expanded(child: _tab('Departures', !_arrivals, () => _change(() => _arrivals = false))),
            const SizedBox(width: 8),
            Expanded(child: _tab('Arrivals', _arrivals, () => _change(() => _arrivals = true))),
          ]),
          const SizedBox(height: 8),
          Wrap(spacing: 8, runSpacing: 8, children: [
            _chip('Now', null, () => _change(_setNow), on: _now),
            _chip(dayAndMonth(_day), Icons.calendar_today_outlined, _pickDate, label: 'Date: ${longDate(_day)}'),
            _chip(clock(_time), Icons.schedule, _pickTime, label: 'From ${clock(_time)}'),
            _chip(_other == null ? (_arrivals ? 'Coming from' : 'Calling at') : '${_arrivals ? 'From' : 'To'} ${_other!.$2}', Icons.place_outlined, _pickOther, on: _other != null),
            if (_other != null) _chip('Any station', Icons.close, () => _change(() => _other = null)),
          ]),
        ]),
      );

  Widget _tab(String text, bool on, VoidCallback onTap) => Semantics(
        button: true,
        selected: on,
        child: InkWell(
          onTap: on ? null : onTap,
          child: Container(
            height: 48,
            alignment: Alignment.center,
            decoration: BoxDecoration(border: Border(bottom: BorderSide(color: on ? yellow : Colors.white24, width: 3))),
            child: Text(text, style: TextStyle(fontSize: 17, fontWeight: on ? FontWeight.w700 : FontWeight.w400, color: Colors.white)),
          ),
        ),
      );

  Widget _chip(String text, IconData? icon, VoidCallback onTap, {bool on = false, String? label}) {
    final ink = on ? deep : Colors.white;
    return Semantics(
      button: true,
      selected: on,
      label: label ?? text,
      excludeSemantics: true,
      child: Material(
        color: on ? yellow : Colors.transparent,
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(5), side: BorderSide(color: on ? yellow : Colors.white54)),
        child: InkWell(
          onTap: onTap,
          borderRadius: BorderRadius.circular(5),
          child: Padding(
            padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 11),
            child: Row(mainAxisSize: MainAxisSize.min, children: [
              if (icon != null) Padding(padding: const EdgeInsets.only(right: 6), child: Icon(icon, size: 18, color: ink)),
              Flexible(child: Text(text, overflow: TextOverflow.ellipsis, style: TextStyle(fontSize: 16, fontWeight: FontWeight.w600, color: ink))),
            ]),
          ),
        ),
      ),
    );
  }

  Widget _board(BuildContext context) => FutureBuilder(
        future: _trains,
        builder: (context, found) {
          if (found.connectionState != ConnectionState.done) return const Center(child: CircularProgressIndicator());
          if (found.hasError) {
            return Note('These trains couldn’t be read. If this keeps happening, untick the station, then add it again.', action: 'Try again', onAction: () => _change(() {}));
          }
          final trains = found.data!, atStart = _time == 0 && !_day.isAfter(_first);
          return ListView.builder(
            key: ValueKey((_day, _time, _arrivals, _other)),
            itemCount: trains.length + 2,
            itemBuilder: (context, n) {
              if (n == 0) {
                return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                  const NotLive(),
                  if (!atStart) Padding(padding: const EdgeInsets.symmetric(horizontal: 4), child: TextButton(onPressed: _earlier, child: const Text('Earlier trains', style: TextStyle(fontSize: 16, fontWeight: FontWeight.w600)))),
                  _date(context, _day),
                  if (trains.isEmpty || trains.first.day != _day) const Padding(padding: EdgeInsets.all(16), child: Text('No more trains on this date.', style: TextStyle(fontSize: 18))),
                ]);
              }
              if (n == trains.length + 1) {
                final next = addDays(trains.isEmpty ? _day : trains.last.day, 1);
                if (next.isAfter(_last)) return const SizedBox(height: 24);
                return Padding(
                  padding: const EdgeInsets.all(16),
                  child: Align(alignment: Alignment.centerLeft, child: FilledButton(onPressed: () => _change(() => _start(next, 0)), child: Text('Trains on ${dayAndMonth(next)}'))),
                );
              }
              final s = trains[n - 1];
              final row = _row(s);
              return s.day != _day && (n == 1 || trains[n - 2].day != s.day) ? Column(crossAxisAlignment: CrossAxisAlignment.start, children: [_date(context, s.day), row]) : row;
            },
          );
        },
      );

  Widget _date(BuildContext context, DateTime day) => Container(
        width: double.infinity,
        padding: const EdgeInsets.fromLTRB(16, 10, 16, 10),
        decoration: BoxDecoration(border: Border(bottom: BorderSide(color: context.colours.ink, width: 2))),
        child: Semantics(header: true, child: Text(longDate(day), style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w700))),
      );

  Widget _row(Service s) => BoardRow(
        time: clock(s.time),
        place: _arrivals ? 'From ${s.place}' : s.place,
        details: [
          '${s.operator}${s.mode == 'train' ? '' : ', ${s.mode}'}',
          if (s.otherTime case final time?) '${_arrivals ? 'Leaves' : 'Arrives'} ${_other?.$2} ${clock(time)}',
        ],
        odds: s.odds,
        onTap: () => Navigator.push(context, MaterialPageRoute<void>(builder: (_) => TrainPage(store: widget.store, stations: widget.stations, crs: widget.crs, uid: s.uid, started: s.started, seq: s.seq, now: widget.now))),
      );
}

class _PickStation extends StatefulWidget {
  const _PickStation(this.stations);
  final Stations stations;
  @override
  State<_PickStation> createState() => _PickStationState();
}

class _PickStationState extends State<_PickStation> {
  var _text = '';

  @override
  Widget build(BuildContext context) {
    final found = plain(_text).isEmpty ? widget.stations.all : widget.stations.search(_text);
    return Padding(
      padding: EdgeInsets.fromLTRB(16, 16, 16, MediaQuery.viewInsetsOf(context).bottom),
      child: Column(children: [
        TextField(
          autofocus: true,
          autocorrect: false,
          decoration: const InputDecoration(hintText: 'Name or code', prefixIcon: Icon(Icons.search), border: OutlineInputBorder()),
          onChanged: (text) => setState(() => _text = text),
        ),
        Expanded(
          child: ListView.builder(
            itemCount: found.length,
            itemBuilder: (context, n) => ListTile(
              title: Text(found[n].name),
              trailing: Text(found[n].crs, style: TextStyle(fontSize: 16, color: context.colours.soft)),
              onTap: () => Navigator.pop(context, found[n]),
            ),
          ),
        ),
      ]),
    );
  }
}
