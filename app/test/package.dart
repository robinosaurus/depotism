import 'dart:convert';
import 'dart:io';

import 'package:crypto/crypto.dart';
import 'package:sqlite3/sqlite3.dart';

/// A tiny download for a made-up station, AAA. The date it is made for is Wednesday 13 January 2027.
void makePackage(String path, {String extra = ''}) {
  final db = sqlite3.open(path);
  db.execute('''
    CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT) WITHOUT ROWID;
    CREATE TABLE places (id INTEGER PRIMARY KEY, tpl TEXT, crs TEXT, name TEXT, hides INTEGER);
    CREATE TABLE guesses (id INTEGER PRIMARY KEY, used TEXT$extra);
    CREATE TABLE trains (uid TEXT, id INTEGER, type TEXT, first INTEGER, last INTEGER, days INTEGER,
                         mode TEXT, operator TEXT, pattern INTEGER, PRIMARY KEY (uid, id)) WITHOUT ROWID;
    CREATE TABLE calls (pattern INTEGER, seq INTEGER, place INTEGER, arr INTEGER, dep INTEGER, booked TEXT, guess INTEGER,
                        PRIMARY KEY (pattern, seq)) WITHOUT ROWID;
    CREATE TABLE here (pattern INTEGER, seq INTEGER, PRIMARY KEY (pattern, seq)) WITHOUT ROWID;
    INSERT INTO meta VALUES ('format', '1'), ('station', 'AAA'), ('last', '20271211');
    INSERT INTO places VALUES (1, 'AAAA', 'AAA', 'Aytown', 0), (2, 'BBBB', 'BBB', 'Beeford', 1), (3, 'CCCC', 'CCC', 'Ceeham', 0);
    INSERT INTO guesses (id, used) VALUES (1, '{"1": 7, "2": 3}');
    -- A to C by way of B, C to A, and one that sets off before midnight
    INSERT INTO calls VALUES (1, 0, 1, NULL, 600, '1', 1), (1, 1, 2, 620, 621, '4', NULL), (1, 2, 3, 640, NULL, '2', NULL),
                             (2, 0, 3, NULL, 700, '2', NULL), (2, 1, 1, 730, NULL, '3', NULL),
                             (3, 0, 3, NULL, 1430, '2', NULL), (3, 1, 1, 10, 12, '3', NULL), (3, 2, 2, 30, NULL, '1', NULL),
                             (4, 0, 1, NULL, 605, '2', 1), (4, 1, 3, 640, NULL, '2', NULL);
    INSERT INTO here VALUES (1, 0), (2, 1), (3, 1), (4, 0);
    INSERT INTO trains VALUES
      ('T1', 1, 'P', 20261213, 20270515, 31, 'train', 'CH', 1), ('T1', 2, 'O', 20270113, 20270113, 4, 'train', 'CH', 4),
      ('T1', 3, 'C', 20270114, 20270114, 8, NULL, NULL, NULL),
      ('T2', 4, 'P', 20261213, 20270515, 31, 'bus', 'GW', 2), ('T3', 5, 'P', 20261213, 20270515, 31, 'train', 'ZZ', 3);
  ''');
  db.close();
}

/// An index.json entry and the file it describes.
(List<Object>, List<int>) packed(String path) {
  final content = File(path).readAsBytesSync(), small = gzip.encode(content);
  return ([sha256.convert(content).toString().substring(0, 12), small.length, content.length], small);
}

String indexJson(Map<String, List<Object>> packages, {int format = 1, String built = '2027-01-10', String last = '2027-12-11'}) => jsonEncode({
      'format': format, 'built': built, 'first': '2027-01-08', 'last': last, 'current_timetable': '2026-12-13', 'next_timetable': null, //
      'history': {'first': '2026-12-16', 'last': '2027-01-09', 'days': 25}, 'stations': ['0123456789ab', 1, 1], 'packages': packages,
    });
