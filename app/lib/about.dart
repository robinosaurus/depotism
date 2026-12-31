import 'package:material_ui/material_ui.dart';

import 'clock.dart';
import 'look.dart';
import 'store.dart';

/// The mobile data setting, how it works and the credits.
class About extends StatelessWidget {
  const About({super.key, required this.store});
  final Store store;

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: const Text('About and settings')),
        body: SafeArea(
          child: ListenableBuilder(
            listenable: store,
            builder: (context, _) => ListView(padding: const EdgeInsets.only(bottom: 24), children: [
              SwitchListTile(
                title: const Text('Download on mobile data', style: TextStyle(fontSize: 18, fontWeight: FontWeight.w600)),
                subtitle: Text('Otherwise stations and updates wait for Wi-Fi.', style: context.small),
                value: store.mobileData,
                onChanged: store.allowMobileData,
              ),
              const Divider(),
              ..._part('Updates', [
                if (store.index case final index?) 'The timetable on this phone is from ${longDate(index.built)}.',
                if (store.index case Index(historyFirst: final first?, historyLast: final last?)) 'Past journeys are from ${shortDate(first)} to ${shortDate(last)}.',
                'It’s rebuilt about once a month. The app looks for a newer one each day, when it can.',
                if (store.checkError case final error?) 'The last check didn’t work: $error.',
              ]),
              Padding(
                padding: const EdgeInsets.fromLTRB(16, 4, 16, 0),
                child: Align(alignment: Alignment.centerLeft, child: FilledButton(onPressed: store.checking ? null : () => store.refresh(force: true), child: Text(store.checking ? 'Checking' : 'Check for updates'))),
              ),
              ..._part('How it works', [
                '“Predicted” is the platform the train used most on past journeys. “Timetabled” is the one in the timetable, shown when past journeys don’t help.',
                'Nothing here is live, so check the boards before you travel.',
              ]),
              _link('The full method', 'https://depotism.com/methods'),
              ..._part('Privacy', [
                'There’s no account and no tracking. Your stations stay on your phone. The app only downloads their files from depotism.com, and Cloudflare, which delivers them, handles your internet address.',
              ]),
              _link('Privacy page', 'https://depotism.com/privacy'),
              ..._part('Thanks', [
                'David Wheatley keeps the archives of platforms and timetables that this is made from, at ilovetrains.co.uk.',
                'Powered by National Rail Enquiries.',
                'Contains information of Network Rail Infrastructure Limited, used under its data feeds licence.',
                'Station names are from NaPTAN. Contains public sector information licensed under the Open Government Licence v3.0.',
                'Depotism is independent. None of these organisations endorses it or is responsible for its predictions.',
              ]),
              _link('National Rail Enquiries', 'https://www.nationalrail.co.uk/'),
              _link('Network Rail’s licence', 'https://www.networkrail.co.uk/who-we-are/transparency-and-ethics/transparency/open-data-feeds/network-rail-infrastructure-limited-data-feeds-licence'),
              _link('Open Government Licence', 'https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/'),
              Padding(
                padding: const EdgeInsets.fromLTRB(16, 8, 16, 0),
                child: Align(alignment: Alignment.centerLeft, child: TextButton(style: TextButton.styleFrom(padding: EdgeInsets.zero), onPressed: () => showLicensePage(context: context, applicationName: 'Depotism'), child: const Text('Software licences', style: TextStyle(fontSize: 16)))),
              ),
            ]),
          ),
        ),
      );

  List<Widget> _part(String heading, List<String> lines) => [
        Padding(padding: const EdgeInsets.fromLTRB(16, 22, 16, 4), child: Semantics(header: true, child: Text(heading, style: const TextStyle(fontSize: 21, fontWeight: FontWeight.w700)))),
        for (final line in lines) Padding(padding: const EdgeInsets.fromLTRB(16, 4, 16, 4), child: Text(line, style: const TextStyle(fontSize: 16, height: 1.5))),
      ];

  Widget _link(String text, String address) => Padding(padding: const EdgeInsets.symmetric(horizontal: 16), child: Align(alignment: Alignment.centerLeft, child: WebLink(text, address)));
}
