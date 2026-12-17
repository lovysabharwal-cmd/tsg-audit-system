import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:tsg_auditor/theme.dart';
import 'package:tsg_auditor/widgets/fx.dart';

Widget _wrap(Widget child, ThemeData t) => MaterialApp(theme: t, home: Scaffold(body: GlowBackground(child: ListView(children: [child]))));

void main() {
  for (final (name, t) in [('dark', buildDarkTheme()), ('light', buildTheme())]) {
    testWidgets('execution stepper renders every step ($name)', (tester) async {
      tester.view.physicalSize = const Size(1080, 2340);
      tester.view.devicePixelRatio = 3;
      for (final step in AuditStep.values) {
        await tester.pumpWidget(_wrap(ExecutionSteps(step), t));
        await tester.pumpAndSettle();
        expect(find.text('Questions'), findsOneWidget);
        expect(tester.takeException(), isNull);
      }
    });

    testWidgets('metric tiles, GPS badge and glass card lay out on a phone ($name)', (tester) async {
      tester.view.physicalSize = const Size(1080, 2340);
      tester.view.devicePixelRatio = 3;
      await tester.pumpWidget(_wrap(Column(children: [
        GridView.count(crossAxisCount: 3, shrinkWrap: true, childAspectRatio: 1, children: const [
          MetricTile('Assigned', 12, Icons.assignment_outlined, TsgColors.brand),
          MetricTile('In progress', 3, Icons.play_circle_outline, TsgColors.info, selected: true),
          MetricTile('Completed', 1, Icons.verified_outlined, TsgColors.good),
        ]),
        const GpsBadge(accuracy: 12, inside: true),
        const GpsBadge(searching: true),
        const GlassCard(child: Text('hello')),
      ]), t));
      await tester.pump(const Duration(seconds: 1));
      expect(find.text('12'), findsOneWidget);
      expect(find.textContaining('GPS ±12 m'), findsOneWidget);
      expect(tester.takeException(), isNull);
    });
  }
}
