import 'dart:convert';
import 'dart:io';

import 'package:depotism/wording.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  test('says what the website says', () {
    final cases = (jsonDecode(File('test/wording_cases.json').readAsStringSync()) as List).cast<Map<String, dynamic>>();
    expect(cases.length, greaterThan(500));
    for (final c in cases) {
      final odds = Odds(booked: c['booked'], normally: c['normally'], used: c['used'], lengths: c['lengths'], hidden: c['hidden'], last: c['last']);
      final v = odds.platform, length = odds.length;
      expect([v.label, v.platform, v.text], c['verdict'], reason: '$c');
      expect(odds.runnerUp, c['runner_up'], reason: '$c');
      expect(length == null ? null : [length.sizes.isEmpty ? 'varies' : length.sizes.join('/'), length.text, length.second], c['length'], reason: '$c');
    }
  });
}
