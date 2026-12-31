import 'package:depotism/clock.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  test('British time, on both sides of each clock change', () {
    String uk(String utc) => ukTime(DateTime.parse(utc)).toIso8601String().substring(0, 16);
    expect(uk('2027-01-13T09:00Z'), '2027-01-13T09:00');
    expect(uk('2027-03-28T00:59Z'), '2027-03-28T00:59');
    expect(uk('2027-03-28T01:00Z'), '2027-03-28T02:00');
    expect(uk('2027-10-31T00:59Z'), '2027-10-31T01:59');
    expect(uk('2027-10-31T01:00Z'), '2027-10-31T01:00');
    expect(uk('2026-10-25T00:30Z'), '2026-10-25T01:30');
    expect(uk('2027-06-30T23:30Z'), '2027-07-01T00:30');
  });

  test('dates and times as text', () {
    expect(dayNumber(parseDate('2027-01-13')), 20270113);
    expect(weekdayBit(parseDate('2027-01-13')), 4);
    expect(longDate(parseDate('2027-01-13')), 'Wednesday 13 January 2027');
    expect(addDays(parseDate('2026-12-31'), 1), parseDate('2027-01-01'));
    expect(clock(65), '01:05');
  });
}
