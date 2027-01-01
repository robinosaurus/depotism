/// Dates and times as the timetable has them: British time, whatever the phone is set to.
/// Dates are UTC midnights, so adding a day never meets a clock change.
library;

const _days = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'];
const _months = [
  'January', 'February', 'March', 'April', 'May', 'June', 'July', //
  'August', 'September', 'October', 'November', 'December',
];

/// The time in Britain, held in the UTC fields.
DateTime ukTime(DateTime moment) {
  final utc = moment.toUtc();
  DateTime change(int month) {
    final end = DateTime.utc(utc.year, month, 31, 1); // the clocks change at 01:00 UTC on the last Sunday
    return end.subtract(Duration(days: end.weekday % 7));
  }

  final summer = !utc.isBefore(change(3)) && utc.isBefore(change(10));
  return summer ? utc.add(const Duration(hours: 1)) : utc;
}

DateTime dateOf(DateTime time) => DateTime.utc(time.year, time.month, time.day);
int minutesOf(DateTime time) => time.hour * 60 + time.minute;
DateTime addDays(DateTime day, int n) => DateTime.utc(day.year, day.month, day.day + n);

/// From text such as 2027-01-13.
DateTime parseDate(String text) => dateOf(DateTime.parse(text));

/// 2027-01-13
String isoDate(DateTime day) => day.toIso8601String().substring(0, 10);

/// 20270113, as the downloads have it.
int dayNumber(DateTime day) => day.year * 10000 + day.month * 100 + day.day;

/// 1 for Monday, 2 for Tuesday, 4 for Wednesday and so on.
int weekdayBit(DateTime day) => 1 << (day.weekday - 1);

String clock(int minutes) => '${'${minutes ~/ 60}'.padLeft(2, '0')}:${'${minutes % 60}'.padLeft(2, '0')}';
String longDate(DateTime day) => '${_days[day.weekday - 1]} ${day.day} ${_months[day.month - 1]} ${day.year}';
String shortDate(DateTime day) => '${day.day} ${_months[day.month - 1].substring(0, 3)} ${day.year}';
String dayAndMonth(DateTime day) => '${_days[day.weekday - 1].substring(0, 3)} ${day.day} ${_months[day.month - 1].substring(0, 3)}';
