import 'dart:io';

import 'package:depotism/stations.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  final stations = Stations.parse(File('assets/stations.json').readAsStringSync());
  String first(String text) => stations.search(text).firstOrNull?.crs ?? '';

  test('every station is there', () => expect(stations.all.length, greaterThan(2500)));

  test('finds a station by code, name or part of it', () {
    expect(first('myb'), 'MYB');
    expect(first('marylebone'), 'MYB');
    expect(first('Kings Cross'), 'KGX');
    expect(first('oxf'), 'OXF');
    expect(first('clapham j'), 'CLJ');
    expect(first('saint pancras'), 'STP');
  });

  test('allows for typos, and gives nothing for nonsense', () {
    expect(first('marlyebone'), 'MYB');
    expect(first('claphm junction'), 'CLJ');
    expect(first('edinbrugh'), 'EDB');
    expect(stations.search('qqqqqq'), isEmpty);
    expect(stations.search('  '), isEmpty);
  });
}
