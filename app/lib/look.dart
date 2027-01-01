/// The website's colours, type and platform sign.
library;

import 'package:material_ui/material_ui.dart';
import 'package:url_launcher/url_launcher.dart';

import 'clock.dart';
import 'wording.dart';

const yellow = Color(0xFFFFD200), deep = Color(0xFF00324A);

/// The colours of site.css, by the same names.
class Colours extends ThemeExtension<Colours> {
  const Colours({required this.bg, required this.ink, required this.soft, required this.line, required this.tint, required this.blue, required this.link, required this.warn});
  final Color bg, ink, soft, line, tint, blue, link, warn;

  static const light = Colours(
    bg: Color(0xFFFFFFFF), ink: Color(0xFF0C2531), soft: Color(0xFF4B616B), line: Color(0xFFCFDADD), //
    tint: Color(0xFFE6F0F2), blue: Color(0xFF00415E), link: Color(0xFF00557A), warn: Color(0xFFA3270F),
  );
  static const dark = Colours(
    bg: Color(0xFF0B1B24), ink: Color(0xFFE9F1F3), soft: Color(0xFFA4B8C0), line: Color(0xFF2A414D), //
    tint: Color(0xFF102834), blue: Color(0xFF003A54), link: Color(0xFF8BD0EE), warn: Color(0xFFFF9D87),
  );

  @override
  Colours copyWith() => this;
  @override
  Colours lerp(Colours? other, double t) => t < .5 ? this : other ?? this;
}

extension Look on BuildContext {
  Colours get colours => Theme.of(this).extension<Colours>()!;
  TextStyle get small => TextStyle(fontSize: 15, height: 1.4, color: colours.soft);
}

const figures = [FontFeature.tabularFigures()];

/// Material spaces letters out more than the website does.
const _even = TextStyle(letterSpacing: 0);

ThemeData theme(Brightness brightness) {
  final c = brightness == Brightness.light ? Colours.light : Colours.dark;
  final button = ButtonStyle(
    backgroundColor: WidgetStateProperty.resolveWith((s) => s.contains(WidgetState.disabled) ? c.line : yellow),
    foregroundColor: WidgetStateProperty.resolveWith((s) => s.contains(WidgetState.disabled) ? c.soft : deep),
    shape: const WidgetStatePropertyAll(RoundedRectangleBorder(borderRadius: BorderRadius.all(Radius.circular(5)))),
    minimumSize: const WidgetStatePropertyAll(Size(48, 48)),
    textStyle: const WidgetStatePropertyAll(TextStyle(fontFamily: 'Hanken', fontFamilyFallback: ['HankenExt'], fontSize: 17, fontWeight: FontWeight.w700)),
  );
  return ThemeData(
    brightness: brightness,
    textTheme: const TextTheme(bodyLarge: _even, bodyMedium: _even, bodySmall: _even, titleMedium: _even, titleSmall: _even, labelLarge: _even),
    fontFamily: 'Hanken',
    fontFamilyFallback: const ['HankenExt'],
    colorScheme: ColorScheme.fromSeed(seedColor: const Color(0xFF00415E), brightness: brightness).copyWith(
      primary: c.link, onPrimary: c.bg, surface: c.bg, onSurface: c.ink, onSurfaceVariant: c.soft, outline: c.soft, outlineVariant: c.line, error: c.warn,
    ),
    scaffoldBackgroundColor: c.bg,
    dividerTheme: DividerThemeData(color: c.line, space: 1, thickness: 1),
    appBarTheme: AppBarTheme(
      backgroundColor: c.blue, foregroundColor: Colors.white, elevation: 0, scrolledUnderElevation: 0, centerTitle: false,
      titleTextStyle: const TextStyle(fontFamily: 'Hanken', fontFamilyFallback: ['HankenExt'], fontSize: 21, fontWeight: FontWeight.w700, color: Colors.white),
    ),
    filledButtonTheme: FilledButtonThemeData(style: button),
    checkboxTheme: CheckboxThemeData(
      fillColor: WidgetStateProperty.resolveWith((s) => s.contains(WidgetState.selected) ? yellow : null),
      checkColor: const WidgetStatePropertyAll(deep),
    ),
    extensions: [c],
  );
}

/// The yellow platform sign with its label.
class Sign extends StatelessWidget {
  const Sign(this.verdict, {super.key});
  final Verdict verdict;

  @override
  Widget build(BuildContext context) {
    final platform = verdict.platform;
    if (platform.isEmpty) return const SizedBox(width: 82);
    return SizedBox(
      width: 82,
      child: Column(children: [
        Container(
          constraints: const BoxConstraints(minWidth: 56, minHeight: 56),
          padding: EdgeInsets.symmetric(horizontal: platform.length > 3 ? 3 : 8),
          decoration: BoxDecoration(color: yellow, borderRadius: BorderRadius.circular(5)),
          child: Center(
            widthFactor: 1,
            heightFactor: 1,
            child: Text(platform,
                semanticsLabel: 'Platform ${platform.replaceAll('/', ' or ')}',
                style: TextStyle(fontSize: platform.length > 3 ? 18 : 30, height: 1, fontWeight: FontWeight.w700, color: deep)),
          ),
        ),
        const SizedBox(height: 4),
        Text(verdict.label, style: TextStyle(fontSize: 14, height: 1.3, color: context.colours.soft)),
      ]),
    );
  }
}

/// The words beside a platform, then the train's usual length.
class OddsText extends StatelessWidget {
  const OddsText(this.odds, {super.key, this.length = true});
  final Odds odds;
  final bool length;

  @override
  Widget build(BuildContext context) {
    final second = odds.runnerUp, cars = length ? odds.length : null;
    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      Text(odds.platform.text, style: const TextStyle(fontSize: 16, height: 1.5, fontFeatures: figures)),
      if (second.isNotEmpty) Padding(padding: const EdgeInsets.only(top: 4), child: Text(second, style: context.small.copyWith(fontFeatures: figures))),
      if (cars != null) TrainLength(cars),
    ]);
  }
}

/// A small drawing of the train at its usual length. Tapping it shows the details.
class TrainLength extends StatefulWidget {
  const TrainLength(this.length, {super.key});
  final Length length;
  @override
  State<TrainLength> createState() => _TrainLengthState();
}

class _TrainLengthState extends State<TrainLength> {
  var _open = false;

  @override
  Widget build(BuildContext context) {
    final (:sizes, :text, :second) = widget.length;
    final soft = context.colours.soft;
    final label = sizes.isEmpty ? 'varies' : sizes.join('/');
    final longest = sizes.isEmpty ? 1 : sizes.last, solid = sizes.isEmpty ? 0 : sizes.first;
    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      Semantics(
        button: true,
        label: 'Usual length: $label${sizes.isEmpty ? '' : longest == 1 ? ' carriage' : ' carriages'}',
        excludeSemantics: true,
        child: InkWell(
          onTap: () => setState(() => _open = !_open),
          child: ConstrainedBox(
            constraints: const BoxConstraints(minHeight: 44),
            child: Row(mainAxisSize: MainAxisSize.min, children: [
              Flexible(child: FittedBox(fit: BoxFit.scaleDown, child: CustomPaint(size: Size(longest * 16, 13), painter: _Carriages(longest, solid, soft)))),
              const SizedBox(width: 8),
              Text(label, style: TextStyle(fontSize: 16, fontWeight: FontWeight.w600, color: soft)),
            ]),
          ),
        ),
      ),
      if (_open) Text(second.isEmpty ? text : '$text\n$second', style: context.small.copyWith(fontFeatures: figures)),
    ]);
  }
}

/// The drawing on the website: one carriage each, with those that only the longer of two tied lengths has faint.
class _Carriages extends CustomPainter {
  const _Carriages(this.longest, this.solid, this.colour);
  final int longest, solid;
  final Color colour;

  @override
  void paint(Canvas canvas, Size size) {
    for (var n = 0; n < longest; n++) {
      final x = n * 16.0, front = n == longest - 1;
      final car = Path()..fillType = PathFillType.evenOdd;
      if (front) {
        car
          ..moveTo(x + 2, 1)
          ..relativeLineTo(7, 0)
          ..relativeCubicTo(4, 0, 6, 4, 6, 7)
          ..relativeQuadraticBezierTo(0, 2, -2, 2)
          ..relativeLineTo(-11, 0)
          ..relativeQuadraticBezierTo(-2, 0, -2, -2)
          ..relativeLineTo(0, -5)
          ..relativeQuadraticBezierTo(0, -2, 2, -2)
          ..close();
      } else {
        car.addRRect(RRect.fromRectAndRadius(Rect.fromLTWH(x, 1, 14, 9), const Radius.circular(2)));
      }
      car
        ..addRect(Rect.fromLTWH(x + 3, 3.5, 3, 3))
        ..addRect(Rect.fromLTWH(x + 8, 3.5, front ? 2 : 3, 3))
        ..addRect(Rect.fromLTWH(x + 2.5, 11, 3, 1.5))
        ..addRect(Rect.fromLTWH(x + 8.5, 11, 3, 1.5));
      canvas.drawPath(car, Paint()..color = n < longest - solid ? colour.withValues(alpha: .35) : colour);
    }
  }

  @override
  bool shouldRepaint(_Carriages old) => old.longest != longest || old.solid != solid || old.colour != colour;
}

/// One line of a board: a time, a place, the platform and the words.
class BoardRow extends StatelessWidget {
  const BoardRow({super.key, required this.time, required this.place, required this.details, required this.odds, this.onTap, this.length = true, this.here = false});
  final String time, place;
  final List<String> details;
  final Odds odds;
  final VoidCallback? onTap;
  final bool length;

  /// This is the station the person came from, so it stands out.
  final bool here;

  @override
  Widget build(BuildContext context) {
    final c = context.colours;
    return Material(
      color: here ? c.tint : c.bg,
      child: InkWell(
        onTap: onTap,
        child: Container(
          padding: const EdgeInsets.fromLTRB(16, 14, 8, 14),
          decoration: BoxDecoration(border: Border(bottom: BorderSide(color: c.line))),
          child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
            SizedBox(
              width: MediaQuery.textScalerOf(context).scale(58),
              child: Text(time, style: const TextStyle(fontSize: 21, height: 1.25, fontWeight: FontWeight.w700, fontFeatures: figures)),
            ),
            const SizedBox(width: 12),
            Expanded(
              child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
                  Expanded(
                    child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                      Text(place, style: TextStyle(fontSize: 18, height: 1.3, fontWeight: FontWeight.w600, color: onTap == null ? c.ink : c.link)),
                      for (final line in details)
                        Padding(padding: const EdgeInsets.only(top: 3), child: Text(line, style: TextStyle(fontSize: 16, height: 1.4, color: c.soft))),
                    ]),
                  ),
                  const SizedBox(width: 8),
                  Sign(odds.platform),
                ]),
                const SizedBox(height: 4),
                Padding(padding: const EdgeInsets.only(right: 8), child: OddsText(odds, length: length)),
              ]),
            ),
          ]),
        ),
      ),
    );
  }
}

/// A line of text that is a link to a web page.
class WebLink extends StatelessWidget {
  const WebLink(this.text, this.address, {super.key});
  final String text, address;

  @override
  Widget build(BuildContext context) => InkWell(
        onTap: () async {
          final messages = ScaffoldMessenger.of(context);
          if (!await launchUrl(Uri.parse(address), mode: LaunchMode.externalApplication)) {
            messages.showSnackBar(const SnackBar(content: Text('No browser could open this page.')));
          }
        },
        child: Padding(
          padding: const EdgeInsets.symmetric(vertical: 8),
          child: Text(text, style: TextStyle(fontSize: 16, color: context.colours.link, decoration: TextDecoration.underline, decorationColor: context.colours.link)),
        ),
      );
}

/// Says that nothing here is live, with the way to what is.
class NotLive extends StatelessWidget {
  const NotLive({super.key, this.train});

  /// The number and starting date of a train running now, to link to its own live times.
  final (String, DateTime)? train;

  @override
  Widget build(BuildContext context) => Padding(
        padding: const EdgeInsets.fromLTRB(16, 12, 16, 4),
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Text('Planned and past platforms, not live.', style: TextStyle(fontSize: 16, color: context.colours.soft)),
          if (train case (final uid, final started)?)
            WebLink('Check this train live at Realtime Trains (needs signal)', 'https://depotism.com/live/$uid/${isoDate(started)}')
          else
            const WebLink('Check live trains at National Rail', 'https://www.nationalrail.co.uk/live-trains/'),
        ]),
      );
}

/// One quiet line that stays at the bottom of the screen while the trains scroll.
class NotLiveBanner extends StatelessWidget {
  const NotLiveBanner({super.key});

  @override
  Widget build(BuildContext context) => Material(
        color: yellow,
        child: SafeArea(
          top: false,
          child: Padding(
            padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 8),
            child: FittedBox(
              fit: BoxFit.scaleDown,
              child: Text('Times and platforms are not live', maxLines: 1, style: context.small.copyWith(color: deep)),
            ),
          ),
        ),
      );
}

class Note extends StatelessWidget {
  const Note(this.text, {super.key, this.action, this.onAction});
  final String text;
  final String? action;
  final VoidCallback? onAction;

  @override
  Widget build(BuildContext context) => Container(
        width: double.infinity,
        color: context.colours.tint,
        padding: const EdgeInsets.fromLTRB(16, 12, 16, 12),
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Text(text, style: const TextStyle(fontSize: 16, height: 1.4)),
          if (action != null) Padding(padding: const EdgeInsets.only(top: 10), child: FilledButton(onPressed: onAction, child: Text(action!))),
        ]),
      );
}

String fileSize(int bytes) => bytes >= 999500 ? '${(bytes / 1e6).toStringAsFixed(1)} MB' : '${(bytes / 1e3).ceil()} KB';
