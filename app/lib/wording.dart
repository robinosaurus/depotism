/// The platform and train length shown for each stop, and the words beside them.
///
/// This is the same set of rules as `verdict`, `runner_up` and `length` in site/pages.py.
/// test/wording_cases.json holds that code's answers, so the two can't drift apart unnoticed.
library;

import 'dart:convert';
import 'dart:math';

/// Past journeys at one stop: how often each platform or length was used.
class Odds {
  const Odds({this.booked, this.normally, this.used, this.lengths, this.hidden = false, this.last = false});

  /// The timetabled platform on this date.
  final String? booked;

  /// The timetabled platform on other dates, where this date has its own version of the train.
  final String? normally;

  /// JSON such as {"1": 7, "2": 3}, or null without past journeys.
  final String? used, lengths;

  /// The station keeps platforms hidden, so its normal timetabled platform must not be shown.
  final bool hidden;

  /// The train ends here.
  final bool last;

  Verdict get platform => _verdict(this);
  String get runnerUp => _runnerUp(this);
  Length? get length => _length(this);
}

typedef Verdict = ({String label, String platform, String text});

/// [sizes] is empty where the length varies too much to draw.
typedef Length = ({List<int> sizes, String text, String second});

final _platform = RegExp(r'^((0|[1-9]\d?)[A-Z]?|[A-Z])$');

/// The platform as a passenger would see it. Codes for tracks and directions become ''.
String known(String? platform) {
  final text = (platform ?? '').toUpperCase();
  return _platform.hasMatch(text) ? text : '';
}

Map<String, int> _counts(String? text) =>
    text == null || text.isEmpty ? {} : (jsonDecode(text) as Map).map((k, v) => MapEntry(k as String, v as int));

/// Never rounded up to 100, or down to 0, when it isn't. Halves go to the even number, as in Python.
int percent(int n, int total) {
  if (n == total) return 100;
  final down = 100 * n ~/ total, twice = 2 * (100 * n % total);
  return min(99, max(1, twice > total || twice == total && down.isOdd ? down + 1 : down));
}

String _journeys(int n) => n == 1 ? 'journey' : 'journeys';

class _Past {
  _Past(String? used) {
    _counts(used).forEach((platform, n) {
      final name = known(platform);
      if (name.isEmpty) {
        unknown += n;
      } else {
        counts[name] = (counts[name] ?? 0) + n;
      }
    });
    total = counts.values.fold(unknown, (a, b) => a + b);
    top = counts.values.fold(0, max);
    first = at(top);
  }

  final counts = <String, int>{};
  int unknown = 0;
  late final int total, top;

  /// More than one platform if they tie.
  late final List<String> first;

  /// Platforms used [n] times, in number order.
  List<String> at(int n) {
    int number(String p) => int.tryParse(RegExp(r'^\d*').stringMatch(p)!) ?? 999;
    return [
      for (final e in counts.entries)
        if (e.value == n) e.key,
    ]..sort((a, b) => number(a) != number(b) ? number(a) - number(b) : a.compareTo(b));
  }

  String often(int n, [String each = '']) => '(${percent(n, total)}% of the time$each, $n of $total past journeys)';

  String sentence(bool last) {
    if (first.length == 2) {
      return '${last ? 'Arrives' : 'Leaves'} equally often ${last ? 'at' : 'from'} platforms ${first.join(' and ')} ${often(top, ' each')}';
    }
    if (total == 1) return '${last ? 'Arrived at' : 'Left from'} platform ${first[0]} on its only past journey';
    return '${top * 2 < total ? 'Most often' : 'Usually'} ${last ? 'arrives at' : 'leaves from'} platform ${first[0]} ${often(top)}';
  }
}

Verdict _verdict(Odds odds) {
  final booked = known(odds.booked), normally = known(odds.normally), past = _Past(odds.used);
  final changed = normally.isNotEmpty && booked.isNotEmpty && normally != booked;
  final shows = booked.isNotEmpty && !odds.hidden;

  Verdict timetabled(String why) => changed
      ? (label: 'Timetabled', platform: booked, text: 'Platform changed to $booked for this date, $why.')
      : (label: 'Timetabled', platform: booked, text: 'Timetabled at platform $booked, $why.');
  Verdict blank(String text) => (label: '', platform: '', text: text);

  if (past.total == 0) {
    if (changed || shows) return timetabled('no data on past journeys');
    return blank(odds.hidden
        ? 'No data on past journeys. This station doesn’t show platforms until shortly before departure.'
        : 'No platform information.');
  }
  if (past.unknown > past.top) {
    final most = past.top == 0
        ? 'past journeys'
        : past.unknown * 2 > past.total
            ? 'most past journeys'
            : '${past.unknown} of ${past.total} past journeys';
    if (changed || shows) return timetabled('unknown for $most');
    return blank(past.top == 0 ? 'Platform unknown.' : 'Platform unknown for $most.');
  }
  if (past.first.length > 2) {
    if (changed || shows) return timetabled('no usual platform from past journeys');
    return blank('No usual platform from past journeys.');
  }

  final record = past.sentence(odds.last);
  final unknown = past.unknown == 0 ? '' : ' Unknown for ${past.unknown} past ${_journeys(past.unknown)}.';
  Verdict predicted(String platform, String rest) => (label: 'Predicted', platform: platform, text: '$record$rest.$unknown');

  final sign = past.first.join('/');
  if (changed) {
    return predicted(
        booked,
        past.first.contains(booked)
            ? ', and its platform has been changed to $booked for this date'
            : ', but its platform has been changed to $booked for this date, which is more likely to be right');
  }
  if (!shows) return predicted(sign, '');
  if (!past.first.contains(booked)) return predicted(sign, ', although it’s timetabled at platform $booked');
  return predicted(
      sign, past.first.length == 1 ? ', which is also its timetabled platform' : ', and it’s timetabled at platform $booked');
}

/// The next most used platform. Only shown when the platform wasn't changed for this date, one platform
/// comes first, and it was used on less than 90% of past journeys.
String _runnerUp(Odds odds) {
  final past = _Past(odds.used), booked = known(odds.booked), normally = known(odds.normally);
  if (past.first.length != 1 ||
      past.unknown > past.top ||
      past.top * 10 >= past.total * 9 ||
      normally.isNotEmpty && booked.isNotEmpty && normally != booked) {
    return '';
  }
  final second = past.counts.values.where((n) => n < past.top).fold(0, max);
  if (second == 0) return '';
  final tied = past.at(second);
  if (tied.length > 2) return 'Otherwise it varies.';
  final each = tied.length == 2;
  return 'Next most often: ${each ? 'platforms' : 'platform'} ${tied.join(' and ')} ${past.often(second, each ? ' each' : '')}.';
}

String _carriages(List<int> lengths) => '${lengths.join(' or ')} ${lengths.length == 1 && lengths[0] == 1 ? 'carriage' : 'carriages'}';

/// How many carriages the train had on past journeys, or null if nothing useful is known.
Length? _length(Odds odds) {
  final all = _counts(odds.lengths), counts = <int, int>{};
  all.forEach((size, runs) {
    final n = int.tryParse(size) ?? 0;
    if (n > 0) counts[n] = (counts[n] ?? 0) + runs;
  });
  final total = all.values.fold<int>(0, (a, b) => a + b);
  final top = counts.values.fold(0, max), unknown = total - counts.values.fold<int>(0, (a, b) => a + b);
  if (top == 0 || unknown > top) return null;

  List<int> at(int runs) => [
        for (final e in counts.entries)
          if (e.value == runs) e.key,
      ]..sort();
  String often(int runs, [String each = '']) => '${percent(runs, total)}% of the time$each';
  String record(int runs) => '$runs of $total past journeys';

  final first = at(top);
  final also = unknown == 0 ? '' : ' Unknown for $unknown past ${_journeys(unknown)}.';
  if (first.length > 2) return (sizes: const [], text: 'No usual length from past journeys.$also', second: '');
  if (first.length == 2) {
    return (sizes: first, text: 'This train has ${_carriages(first)} equally often (${often(top)} each, ${record(top)}).$also', second: '');
  }
  if (total == 1) return (sizes: first, text: 'This train had ${_carriages(first)} on its only past journey.', second: '');
  final second = counts.values.where((n) => n < top).fold(0, max);
  var line = '';
  if (second > 0 && top * 10 < total * 9) {
    final tied = at(second);
    line = tied.length > 2
        ? 'Otherwise it varies.'
        : 'Next most often: ${_carriages(tied)} (${often(second, tied.length == 2 ? ' each' : '')}, ${record(second)}).';
  }
  return (sizes: first, text: '${often(top)} this train has ${_carriages(first)} (${record(top)}).$also', second: line);
}
