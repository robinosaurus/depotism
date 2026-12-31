/// The station list and its search. The list comes with the app, so search works before any download.
library;

import 'dart:convert';
import 'dart:math';

class Station {
  Station(this.crs, this.name) : _plain = plain(name);
  final String crs, name;
  final String _plain;
}

const _accents = {'â': 'a', 'ê': 'e', 'î': 'i', 'ô': 'o', 'û': 'u', 'ŵ': 'w', 'ŷ': 'y', 'á': 'a', 'é': 'e', 'í': 'i', 'ó': 'o', 'ö': 'o', 'ï': 'i'};

/// Text reduced to what matters in a search: King's Cross and kings cross are the same.
String plain(String text) => text
    .toLowerCase()
    .split('')
    .map((c) => _accents[c] ?? c)
    .join()
    .replaceAll('&', ' and ')
    .replaceAll(RegExp(r'[-/().,]'), ' ')
    .replaceAll(RegExp(r'[^a-z0-9 ]'), '')
    .split(' ')
    .where((word) => word.isNotEmpty)
    .map((word) => word == 'saint' ? 'st' : word)
    .join(' ');

class Stations {
  /// [all] has the busiest first.
  Stations(this.all) : _byCode = {for (final s in all) s.crs: s};

  /// From JSON such as [["CLJ", "Clapham Junction"], ...].
  factory Stations.parse(String text) =>
      Stations([for (final [crs, name] in (jsonDecode(text) as List).cast<List>()) Station(crs as String, name as String)]);

  final List<Station> all;
  final Map<String, Station> _byCode;

  String name(String crs) => _byCode[crs]?.name ?? crs;

  /// Best first, then busiest first. A typo is allowed for when nothing else matches.
  List<Station> search(String text, {int limit = 40}) {
    final wanted = plain(text);
    if (wanted.isEmpty) return const [];
    var found = <(num, int)>[];
    for (final (n, s) in all.indexed) {
      final rank = _rank(wanted, s);
      if (rank != null) found.add((rank, n));
    }
    if (found.isEmpty && wanted.length > 3) {
      for (final (n, s) in all.indexed) {
        final score = _closeness(wanted, s._plain);
        if (score >= 0.7) found.add((1 - score, n));
      }
      limit = min(limit, 8);
    }
    found.sort((a, b) => a.$1 != b.$1 ? a.$1.compareTo(b.$1) : a.$2 - b.$2);
    return [for (final (_, n) in found.take(limit)) all[n]];
  }

  static int? _rank(String wanted, Station s) {
    final name = s._plain;
    final short = name.startsWith('london ') ? name.substring(7) : name; // the terminals are listed as London Marylebone
    if (wanted == s.crs.toLowerCase()) return 0;
    if (wanted == name || wanted == short) return 1;
    if (name.startsWith(wanted) || short.startsWith(wanted)) return 2;
    if (name.contains(' $wanted')) return 3;
    return wanted.length > 2 && name.contains(wanted) ? 4 : null;
  }

  /// How alike a search and a name are, from 0 to 1. Compares with part of the name too.
  static double _closeness(String wanted, String name) {
    final words = name.split(' '), length = wanted.split(' ').length;
    var best = 0.0;
    for (final part in {name, for (var n = 0; n + length <= words.length; n++) words.sublist(n, n + length).join(' ')}) {
      final longest = max(wanted.length, part.length);
      if ((wanted.length - part.length).abs() > longest * 0.3) continue;
      best = max(best, 1 - _edits(wanted, part) / longest);
    }
    return best;
  }

  /// Letters added, missed, wrong or swapped with the next.
  static int _edits(String a, String b) {
    var before = <int>[], last = List.generate(b.length + 1, (n) => n);
    for (var i = 1; i <= a.length; i++) {
      final row = [i];
      for (var j = 1; j <= b.length; j++) {
        var least = min(min(row[j - 1], last[j]) + 1, last[j - 1] + (a[i - 1] == b[j - 1] ? 0 : 1));
        if (i > 1 && j > 1 && a[i - 1] == b[j - 2] && a[i - 2] == b[j - 1]) least = min(least, before[j - 2] + 1);
        row.add(least);
      }
      before = last;
      last = row;
    }
    return last[b.length];
  }
}
