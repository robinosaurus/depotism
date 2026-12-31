# How the predictions are made

Many stations keep a train's platform hidden until shortly before it leaves. But the same
train tends to use the same platform from day to day, so its past journeys are a good guide.
Depotism counts them and attaches the count to the timetable.

## 1. Collect what happened

Darwin is the system behind National Rail's departure boards. It sends a message whenever a train's
schedule, forecast, platform or length changes. An archive at ilovetrains.co.uk keeps those messages in
hourly files. `download.py` fetches the hours that cover the last 30 days.

A day's trains don't fit in that day's files. Trains due just after midnight are announced
the day before, and sleepers arrive the next morning, so each day also uses files from either side.

## 2. Work out each train's platform and length

`extract.py` produces one row for each train at each station on each day.

- **Platform used** is the last one Darwin gave. **Planned platform** is the first.
- **Length** is the last number of carriages given for that station. If a train has none anywhere, the
  carriages in its formation message are counted instead, unless the formation changes on the way.
- **When it was made public** is how long before departure the platform stopped being marked as hidden.
- Cancelled trains and stops, empty trains, buses and ships are left out.
- Some small stations never record when a train calls. If the train ran elsewhere and wasn't cancelled
  there, the journey still counts, unless the archive is missing that hour.

## 3. Count by service

`stats.py` groups those rows by the train's ID in the timetable, its operator, origin,
destination, station and time, and counts how often each platform and length was used.

Most trains get a new ID when the timetable changes in May and December, so counting starts again then.
The Monday after a change is left out, because planned platforms were unsettled on it.

## 4. Attach the counts to the timetable

`timetable.py` loads Network Rail's full timetable. `match.py` gives each stop in it the past journeys with
the same train ID, operator, origin and station, in the same timetable, up to 30 minutes apart. The
30 minutes lets a train keep its history on dates when it is retimed. The limit is there because one ID is
sometimes used for quite different trains.

`stations.py` adds station names from NaPTAN, the government's list of stops, corrected by `station_fixes.csv`.

## 5. Choose what to show

- The prediction is the platform used most. If that was on less than 90% of past journeys, the next
  most used is shown too. If two tie for first, both are shown.
- If the timetable moves a train to another platform for one date, that platform is shown
  instead of the usual one.
- With no past journeys, the timetabled platform is shown, labelled as such.
- At stations that hide platforms, the plain timetabled platform isn't shown. A station counts as hiding them
  if, for most of its trains, the platform is usually made public less than 45 minutes ahead, or never.

## How well it works

At London Marylebone on 30 December 2026 and until about 1pm on 31 December, the platform shown was
the one used for 133 of 145 departures (92%). Another 24 had no platform shown.

| | Trains | Shown platform right | Usual platform right |
| --- | --- | --- | --- |
| Platform changed for that date, against past journeys | 115 | 103 (90%) | 3 (3%) |
| All the others | 30 | 30 (100%) | 30 (100%) |

That is one station over the Christmas and New Year period, when many platforms were changed, so it isn't
a figure for the whole country. The platform used is the last one Darwin reported, which isn't always
confirmed by a sensor on the track.

## Limits

- Nothing is live. The website's data is rebuilt once a month, so it misses changes on the day and
  timetable changes made since the last rebuild.
- There is no minimum number of past journeys, so "1 of 1" deserves caution.
- For the first weeks of a new timetable there is little or no history.
- Some operators send few or no lengths, including London Overground, West Midlands Trains and CrossCountry.
- Some platforms are recorded as codes for a track or direction. They are counted, but shown as unknown.
