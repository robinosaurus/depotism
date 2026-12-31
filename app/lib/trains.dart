/// Everything the app reads from a station's download. station-downloads/README.md describes the tables.
///
/// Each function opens the file, reads and closes it in another isolate, so a busy station never makes
/// the screen stutter and an update can replace the file at any time.
library;

import 'dart:isolate';

import 'package:sqlite3/sqlite3.dart';

import 'clock.dart';
import 'wording.dart';

const operators = {
  'AW': 'Transport for Wales', 'CC': 'c2c', 'CH': 'Chiltern Railways', 'CS': 'Caledonian Sleeper', //
  'EM': 'East Midlands Railway', 'ES': 'Eurostar', 'GC': 'Grand Central', 'GN': 'Great Northern',
  'GR': 'LNER', 'GW': 'Great Western Railway', 'GX': 'Gatwick Express', 'HT': 'Hull Trains',
  'HX': 'Heathrow Express', 'IL': 'Island Line', 'LD': 'Lumo', 'LE': 'Greater Anglia',
  'LF': 'Grand Union Trains', 'LM': 'West Midlands Trains', 'LO': 'London Overground',
  'LS': 'Locomotive Services', 'LT': 'London Underground', 'ME': 'Merseyrail', 'NT': 'Northern',
  'NY': 'North Yorkshire Moors Railway', 'SE': 'Southeastern', 'SJ': 'South Yorkshire Supertram',
  'SN': 'Southern', 'SP': 'Swanage Railway', 'SR': 'ScotRail', 'SW': 'South Western Railway',
  'TL': 'Thameslink', 'TP': 'TransPennine Express', 'TW': 'Tyne and Wear Metro', 'TY': 'Vintage Trains',
  'VT': 'Avanti West Coast', 'WR': 'West Coast Railways', 'XC': 'CrossCountry', 'XR': 'Elizabeth line',
};

/// A train at the station on a date.
class Service {
  const Service({required this.uid, required this.started, required this.day, required this.time, required this.seq, required this.place,
    required this.operator, required this.mode, required this.odds, this.otherTime});

  final String uid;

  /// The date it set off, which is the day before for some trains after midnight.
  final DateTime started;

  /// The date and minute it is at this station.
  final DateTime day;
  final int time, seq;

  /// Where it is going, or where it came from in a list of arrivals.
  final String place, operator, mode;
  final Odds odds;

  /// When it gets to, or left, the other station asked for.
  final int? otherTime;
}

class Call {
  const Call({required this.seq, required this.crs, required this.name, required this.arr, required this.dep, required this.nextDay, required this.odds});
  final int seq;
  final String? crs;
  final String name;
  final int? arr, dep;
  final bool nextDay;
  final Odds odds;
}

class Train {
  const Train(this.operator, this.mode, this.calls);
  final String operator, mode;
  final List<Call> calls;
}

const _valid = 'X.first <= :day AND X.last >= :day AND X.days & :weekday';

/// Of all the versions of a train valid on a date, the lowest letter wins: C, N, O, then P.
final _wins = '${_valid.replaceAll('X', 't')} AND NOT EXISTS (SELECT 1 FROM trains o '
    'WHERE o.uid = t.uid AND o.type < t.type AND ${_valid.replaceAll('X', 'o')})';

Future<T> _read<T>(String path, T Function(Database db, String lengths) work) => Isolate.run(() {
      final db = sqlite3.open(path, mode: OpenMode.readOnly);
      try {
        // The lengths column is missing if the full database had none.
        final has = db.select("SELECT 1 FROM pragma_table_info('guesses') WHERE name = 'lengths'").isNotEmpty;
        return work(db, has ? 'g.lengths' : 'NULL');
      } finally {
        db.close();
      }
    });

Map<String, Object?> _on(DateTime day) => {':day': dayNumber(day), ':weekday': weekdayBit(day)};

/// The platform a train is booked on at a stop in its regular version.
const _usual = '''SELECT c.booked FROM trains t JOIN calls c ON c.pattern = t.pattern
    WHERE t.uid = :uid AND t.type = 'P' AND t.first <= :day AND t.last >= :day AND t.days & :weekday AND c.place = :place
    ORDER BY c.seq LIMIT 1''';

/// Every departure or arrival on a date, in time order. With [other], only trains that go on to that
/// station, or for arrivals, that came from it.
Future<List<Service>> services(String path, DateTime day, {bool arrivals = false, String? other}) =>
    _read(path, (db, lengths) {
      final time = arrivals ? 'arr' : 'dep';
      final (otherTime, side, order) = arrivals ? ('dep', '<', 'DESC') : ('arr', '>', 'ASC');
      final otherQuery = other == null
          ? 'NULL'
          : '''(SELECT x.$otherTime FROM calls x JOIN places px ON px.id = x.place WHERE x.pattern = c.pattern
               AND x.seq $side c.seq AND x.$otherTime IS NOT NULL AND px.crs = :other ORDER BY x.seq $order LIMIT 1)''';
      final query = db.prepare('''
          SELECT t.uid, t.type, t.operator, t.mode, c.$time AS time, c.dep, c.seq, c.place, c.booked, p.hides, g.used, $lengths AS lengths,
            (SELECT p2.name FROM calls e JOIN places p2 ON p2.id = e.place WHERE e.pattern = t.pattern
             ORDER BY e.seq ${arrivals ? 'ASC' : 'DESC'} LIMIT 1) AS end, $otherQuery AS other
          FROM trains t JOIN here h ON h.pattern = t.pattern JOIN calls c ON c.pattern = h.pattern AND c.seq = h.seq
          JOIN places p ON p.id = c.place LEFT JOIN guesses g ON g.id = c.guess
          WHERE $_wins AND c.$time IS NOT NULL
          AND (c.$time < (SELECT coalesce(f.dep, f.arr) FROM calls f WHERE f.pattern = t.pattern AND f.seq = 0)) = :overnight''');
      final usual = db.prepare(_usual);
      final found = <Service>[];
      // Trains that set off the evening before are looked up with that date.
      for (final (started, overnight) in [(day, 0), (addDays(day, -1), 1)]) {
        for (final r in query.selectWith(StatementParameters.named({..._on(started), ':overnight': overnight, ':other': ?other}))) {
          if (other != null && r['other'] == null) continue;
          final normally = r['type'] != 'O'
              ? null
              : usual.selectWith(StatementParameters.named({..._on(started), ':uid': r['uid'], ':place': r['place']})).firstOrNull?['booked'];
          found.add(Service(
            uid: r['uid'], started: started, day: day, time: r['time'], seq: r['seq'], place: r['end'],
            operator: operators[r['operator']] ?? r['operator'] ?? '', mode: r['mode'] ?? 'train', otherTime: r['other'],
            odds: Odds(booked: r['booked'], normally: normally as String?, used: r['used'], lengths: r['lengths'], hidden: r['hides'] == 1, last: r['dep'] == null),
          ));
        }
      }
      return found..sort((a, b) {
          final order = a.time != b.time ? a.time - b.time : a.place.compareTo(b.place);
          return order != 0 ? order : a.uid.compareTo(b.uid);
        });
    });

/// A whole train on the date it set off, or null if it doesn't run then.
Future<Train?> train(String path, String uid, DateTime started) => _read(path, (db, lengths) {
      final on = {..._on(started), ':uid': uid};
      final t = db.prepare('SELECT * FROM trains t WHERE t.uid = :uid AND $_wins ORDER BY t.id DESC LIMIT 1').selectWith(StatementParameters.named(on)).firstOrNull;
      if (t == null || t['pattern'] == null) return null;
      final normally = <int, String?>{};
      if (t['type'] == 'O') {
        final regular = db.prepare("SELECT c.place, c.booked FROM trains t JOIN calls c ON c.pattern = t.pattern WHERE t.uid = :uid "
            "AND t.type = 'P' AND ${_valid.replaceAll('X', 't')} ORDER BY c.seq").selectWith(StatementParameters.named(on));
        for (final r in regular) {
          normally.putIfAbsent(r['place'], () => r['booked']);
        }
      }
      final rows = db.select('''SELECT c.*, p.crs, p.name, p.hides, g.used, $lengths AS lengths FROM calls c
          JOIN places p ON p.id = c.place LEFT JOIN guesses g ON g.id = c.guess WHERE c.pattern = ? ORDER BY c.seq''', [t['pattern']]);
      final int begins = rows.first['dep'] ?? rows.first['arr'];
      return Train(operators[t['operator']] ?? t['operator'] ?? '', t['mode'] ?? 'train', [
        for (final r in rows)
          Call(
            seq: r['seq'], crs: r['crs'], name: r['name'], arr: r['arr'], dep: r['dep'],
            nextDay: (r['arr'] ?? r['dep'] as int) < begins,
            odds: Odds(booked: r['booked'], normally: normally[r['place']], used: r['used'], lengths: r['lengths'], hidden: r['hides'] == 1, last: r['dep'] == null),
          ),
      ]);
    });

/// Every other station these trains call at, as (code, name), in name order.
Future<List<(String, String)>> otherStations(String path) => _read(path, (db, _) => [
      for (final r in db.select('''SELECT DISTINCT crs, name FROM places WHERE crs IS NOT NULL
          AND crs != (SELECT value FROM meta WHERE key = 'station') ORDER BY name''')) (r['crs'] as String, r['name'] as String),
    ]);
