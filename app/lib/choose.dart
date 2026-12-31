import 'package:material_ui/material_ui.dart';

import 'home.dart';
import 'look.dart';
import 'stations.dart';
import 'store.dart';

/// Every station, with a tick for each one to keep on the phone.
class Choose extends StatefulWidget {
  const Choose({super.key, required this.store, required this.stations});
  final Store store;
  final Stations stations;
  @override
  State<Choose> createState() => _ChooseState();
}

class _ChooseState extends State<Choose> {
  final _text = TextEditingController();

  /// Those ticked when the page opened stay at the top, so unticking one doesn't move it.
  late final _mine = [for (final crs in widget.store.chosen) Station(crs, widget.stations.name(crs))];
  late final _others = [for (final s in widget.stations.all.take(60)) if (!_mine.any((m) => m.crs == s.crs)) s];

  @override
  void dispose() {
    _text.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final searching = plain(_text.text).isNotEmpty, found = searching ? widget.stations.search(_text.text) : const <Station>[];
    return Scaffold(
      appBar: AppBar(title: const Text('Choose stations')),
      body: ListenableBuilder(
        listenable: widget.store,
        builder: (context, _) => Column(children: [
          Container(
            color: context.colours.blue,
            padding: const EdgeInsets.fromLTRB(16, 0, 16, 16),
            child: TextField(
              controller: _text,
              autocorrect: false,
              textInputAction: TextInputAction.search,
              style: const TextStyle(fontSize: 17),
              decoration: InputDecoration(
                hintText: 'Name or code',
                filled: true,
                fillColor: context.colours.bg,
                prefixIcon: const Icon(Icons.search),
                suffixIcon: _text.text.isEmpty ? null : IconButton(tooltip: 'Clear', icon: const Icon(Icons.close), onPressed: () => setState(_text.clear)),
                border: OutlineInputBorder(borderRadius: BorderRadius.circular(5), borderSide: BorderSide.none),
              ),
              onChanged: (_) => setState(() {}),
            ),
          ),
          Expanded(
            child: searching && found.isEmpty
                ? Padding(
                    padding: const EdgeInsets.all(20),
                    child: Text('Nothing matches “${_text.text.trim()}”. Check the spelling, or use the three-letter code.', style: const TextStyle(fontSize: 18, height: 1.45)),
                  )
                : ListView(keyboardDismissBehavior: ScrollViewKeyboardDismissBehavior.onDrag, children: [
                    if (searching)
                      for (final s in found) _row(s)
                    else ...[
                      if (_mine.isNotEmpty) _heading('Your stations'),
                      for (final s in _mine) _row(s),
                      _heading('Busiest stations'),
                      for (final s in _others) _row(s),
                    ],
                  ]),
          ),
          _bar(context),
        ]),
      ),
    );
  }

  Widget _heading(String text) => Padding(
        padding: const EdgeInsets.fromLTRB(16, 18, 16, 6),
        child: Text(text, style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w700)),
      );

  Widget _row(Station s) {
    final store = widget.store, entry = store.index?.packages[s.crs], ticked = store.chosen.contains(s.crs);
    final none = store.holding(s.crs) == Holding.noTrains;
    return CheckboxListTile(
      key: ValueKey(s.crs),
      controlAffinity: ListTileControlAffinity.leading,
      value: ticked,
      onChanged: none && !ticked ? null : (wanted) => store.choose(s.crs, wanted!),
      title: Text(s.name, style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w600)),
      subtitle: ticked || none ? Status(store: store, crs: s.crs) : null,
      secondary: Column(mainAxisAlignment: MainAxisAlignment.center, crossAxisAlignment: CrossAxisAlignment.end, children: [
        Text(s.crs, style: TextStyle(fontSize: 16, color: context.colours.soft)),
        if (entry != null) Text(fileSize(entry.download), style: context.small),
      ]),
    );
  }

  /// What is waiting, when that needs the person.
  Widget _bar(BuildContext context) {
    final store = widget.store, idle = store.idle;
    final Widget child;
    if (idle.isNotEmpty) {
      child = Note('Ticked stations download on Wi-Fi.', action: 'Download now, ${fileSize(store.downloadSize(idle))}', onAction: () => store.download(idle));
    } else if (store.index == null && !store.checking) {
      child = Note('No connection, so sizes aren’t shown. Ticked stations download when there is one.', action: 'Try again', onAction: () => store.refresh(force: true));
    } else {
      child = const SizedBox(width: double.infinity);
    }
    return Material(color: context.colours.tint, child: SafeArea(top: false, child: child));
  }
}
