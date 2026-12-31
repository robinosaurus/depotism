# Depotism

Predicts which platform a British train will use, and how many carriages it will have, by
counting what the same train did over the last 30 days or so. This is the code behind
[depotism.com](https://depotism.com).

[METHOD.md](METHOD.md) explains how the predictions are made and where they go wrong.

| Folder | What it does |
| --- | --- |
| [`platform-history/`](platform-history/) | downloads the records and the timetable, and builds the database, `depotism.sqlite` |
| [`site/`](site/) | the website, which only reads that database |
| [`station-downloads/`](station-downloads/) | cuts the database into one small file per station, for the app |
| [`app/`](app/) | the Android app, which keeps those files on the phone |

The code is Python and uses only the standard library, plus gunicorn to serve the website. The app is in Flutter.

## Run it yourself

You need Python 3.12 or later and about 12 GB of disk.

    cd platform-history
    python3 run.py --data ../data
    cd ../site
    DEPOTISM_DB=../data/depotism.sqlite python3 app.py

Then open http://127.0.0.1:8080. A first run covers 30 days and takes roughly 10 to 15 minutes of
downloading, then about two hours of processor time shared between the cores. To try it with less,
add `--days 2`.

The records come from [ilovetrains.co.uk](https://ilovetrains.co.uk), which is run by one person.
Please keep the number of downloads at once low, and keep the files you have instead of fetching them again.

## Tests

The tests check the code against a real database, so build one first.

    cd site && DEPOTISM_DB=../data/depotism.sqlite python3 test_site.py

[`station-downloads/README.md`](station-downloads/README.md) has the test for the station files.

## Credits

- **David Wheatley** keeps the archives of Darwin and of the timetable at
  [ilovetrains.co.uk](https://ilovetrains.co.uk). None of this would work without them.
- **National Rail Enquiries**: the platforms and lengths come from
  [Darwin](https://www.nationalrail.co.uk/developers/darwin-data-feeds). Powered by
  [National Rail Enquiries](https://www.nationalrail.co.uk/).
- **Network Rail**: contains information of Network Rail Infrastructure Limited, used under its
  [data feeds licence](https://www.networkrail.co.uk/who-we-are/transparency-and-ethics/transparency/open-data-feeds/network-rail-infrastructure-limited-data-feeds-licence).
- **NaPTAN**: station names and codes, from the Department for Transport. Contains public sector information
  licensed under the [Open Government Licence v3.0](https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/).

Depotism is independent. None of these organisations endorses it or is responsible for its predictions.

## Licence

The code is under the [MIT licence](LICENSE). That doesn't cover the data, which has its owners' terms
above and isn't in this repository, apart from the station names in `app/assets`. Nor does it cover the
Hanken Grotesk font in `site/static` and `app/assets/fonts`, which is under the
[SIL Open Font License](site/static/hanken-OFL.txt).
