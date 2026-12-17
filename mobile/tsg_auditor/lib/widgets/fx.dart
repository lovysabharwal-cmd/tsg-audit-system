import 'dart:ui';

import 'package:flutter/material.dart';

import '../theme.dart';

/// Soft glowing orbs behind a screen (dark theme only; light theme stays clean).
class GlowBackground extends StatelessWidget {
  final Widget child;
  const GlowBackground({super.key, required this.child});
  @override
  Widget build(BuildContext context) {
    final dark = context.isDark;
    return Stack(children: [
      Positioned.fill(child: Container(color: Theme.of(context).scaffoldBackgroundColor)),
      if (dark) ...[
        const Positioned(top: -120, left: -80, child: _Orb(280, TsgColors.brand, .35)),
        const Positioned(top: 140, right: -120, child: _Orb(260, TsgColors.cyan, .18)),
        const Positioned(bottom: -140, left: 40, child: _Orb(300, TsgColors.ai, .16)),
      ],
      Positioned.fill(child: child),
    ]);
  }
}

class _Orb extends StatelessWidget {
  final double size;
  final Color color;
  final double alpha;
  const _Orb(this.size, this.color, this.alpha);
  @override
  Widget build(BuildContext context) => IgnorePointer(child: Container(width: size, height: size,
      decoration: BoxDecoration(shape: BoxShape.circle, gradient: RadialGradient(colors: [color.withValues(alpha: alpha), color.withValues(alpha: 0)]))));
}

/// Frosted-glass card used for hero panels.
class GlassCard extends StatelessWidget {
  final Widget child;
  final EdgeInsets padding;
  final VoidCallback? onTap;
  final Color? glow;
  const GlassCard({super.key, required this.child, this.padding = const EdgeInsets.all(16), this.onTap, this.glow});
  @override
  Widget build(BuildContext context) {
    final dark = context.isDark;
    final r = BorderRadius.circular(18);
    return Container(
      decoration: BoxDecoration(borderRadius: r, boxShadow: [
        if (glow != null) BoxShadow(color: glow!.withValues(alpha: dark ? .25 : .12), blurRadius: 24, spreadRadius: -6),
      ]),
      child: ClipRRect(
        borderRadius: r,
        child: BackdropFilter(
          filter: ImageFilter.blur(sigmaX: dark ? 14 : 0, sigmaY: dark ? 14 : 0),
          child: Material(
            color: dark ? const Color(0xB3151F35) : Colors.white,
            shape: RoundedRectangleBorder(borderRadius: r, side: BorderSide(color: glow?.withValues(alpha: .45) ?? context.borderColor)),
            child: InkWell(onTap: onTap, borderRadius: r, child: Padding(padding: padding, child: child)),
          ),
        ),
      ),
    );
  }
}

/// Number that counts up when it appears or changes.
class CountUpText extends StatelessWidget {
  final num value;
  final TextStyle? style;
  final String suffix;
  const CountUpText(this.value, {super.key, this.style, this.suffix = ''});
  @override
  Widget build(BuildContext context) => TweenAnimationBuilder<double>(
        tween: Tween(begin: 0, end: value.toDouble()), duration: const Duration(milliseconds: 800), curve: Curves.easeOutCubic,
        builder: (_, v, __) => Text('${v.round()}$suffix', style: style));
}

class MetricTile extends StatelessWidget {
  final String label;
  final int value;
  final IconData icon;
  final Color color;
  final VoidCallback? onTap;
  final bool selected;
  const MetricTile(this.label, this.value, this.icon, this.color, {super.key, this.onTap, this.selected = false});
  @override
  Widget build(BuildContext context) => GlassCard(
        onTap: onTap, glow: selected ? color : null, padding: const EdgeInsets.all(12),
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, mainAxisAlignment: MainAxisAlignment.spaceBetween, children: [
          Container(padding: const EdgeInsets.all(6), decoration: BoxDecoration(color: color.withValues(alpha: .15), borderRadius: BorderRadius.circular(9)),
              child: Icon(icon, size: 16, color: color)),
          const SizedBox(height: 8),
          CountUpText(value, style: TextStyle(fontSize: 24, fontWeight: FontWeight.w800, color: context.textColor, height: 1)),
          const SizedBox(height: 2),
          Text(label, style: const TextStyle(fontSize: 12, color: TsgColors.muted), maxLines: 1, overflow: TextOverflow.ellipsis),
        ]),
      );
}

class GradientText extends StatelessWidget {
  final String text;
  final TextStyle style;
  const GradientText(this.text, {super.key, required this.style});
  @override
  Widget build(BuildContext context) => ShaderMask(
        shaderCallback: (r) => const LinearGradient(colors: [Color(0xFF5AA2FF), TsgColors.cyan, Color(0xFFA78BFA)]).createShader(r),
        child: Text(text, style: style.copyWith(color: Colors.white)));
}

class TsgLogo extends StatelessWidget {
  final double size;
  const TsgLogo({super.key, this.size = 56});
  @override
  Widget build(BuildContext context) => Container(
        width: size, height: size, alignment: Alignment.center,
        decoration: BoxDecoration(gradient: TsgColors.gradient, borderRadius: BorderRadius.circular(size * .28),
            boxShadow: [BoxShadow(color: TsgColors.cyan.withValues(alpha: .4), blurRadius: 24, spreadRadius: -4)]),
        child: Text('TSG', style: TextStyle(color: Colors.white, fontWeight: FontWeight.w900, fontSize: size * .32, letterSpacing: .5)));
}

/// The seven stages of an audit, shown at the top of every execution screen.
enum AuditStep { info, location, questions, photos, voice, review, submit }

const auditStepLabels = ['Info', 'Location', 'Questions', 'Photos', 'Voice', 'Review', 'Submit'];
const _stepIcons = [Icons.info_outline, Icons.my_location, Icons.checklist, Icons.photo_camera_outlined, Icons.mic_none, Icons.fact_check_outlined, Icons.send_outlined];

class ExecutionSteps extends StatelessWidget {
  final AuditStep current;
  const ExecutionSteps(this.current, {super.key});
  @override
  Widget build(BuildContext context) {
    final cur = current.index;
    return SizedBox(
      height: 62,
      child: ListView.builder(
        scrollDirection: Axis.horizontal, padding: const EdgeInsets.symmetric(horizontal: 12),
        itemCount: auditStepLabels.length,
        itemBuilder: (c, i) {
          final done = i < cur, active = i == cur;
          final color = done ? TsgColors.good : active ? TsgColors.cyan : TsgColors.muted;
          return Row(children: [
            Column(mainAxisAlignment: MainAxisAlignment.center, children: [
              AnimatedContainer(
                duration: const Duration(milliseconds: 350), curve: Curves.easeOut,
                width: 30, height: 30,
                decoration: BoxDecoration(shape: BoxShape.circle,
                    gradient: active ? TsgColors.gradient : null,
                    color: active ? null : color.withValues(alpha: done ? .18 : .08),
                    border: Border.all(color: color.withValues(alpha: active ? 0 : .5)),
                    boxShadow: active ? [BoxShadow(color: TsgColors.cyan.withValues(alpha: .5), blurRadius: 12)] : null),
                child: Icon(done ? Icons.check : _stepIcons[i], size: 15, color: active ? Colors.white : color),
              ),
              const SizedBox(height: 4),
              Text(auditStepLabels[i], style: TextStyle(fontSize: 10.5, fontWeight: active ? FontWeight.w700 : FontWeight.w500,
                  color: active ? context.textColor : TsgColors.muted)),
            ]),
            if (i < auditStepLabels.length - 1)
              Container(width: 18, height: 2, margin: const EdgeInsets.only(bottom: 16, left: 4, right: 4),
                  decoration: BoxDecoration(borderRadius: BorderRadius.circular(2), color: i < cur ? TsgColors.good : context.borderColor)),
          ]);
        },
      ),
    );
  }
}

/// GPS status pill: accuracy-coloured, pulses while searching.
class GpsBadge extends StatelessWidget {
  final double? accuracy;
  final bool searching;
  final bool? inside;
  const GpsBadge({super.key, this.accuracy, this.searching = false, this.inside});
  @override
  Widget build(BuildContext context) {
    final (Color c, String t) = searching
        ? (TsgColors.info, 'Locating…')
        : accuracy == null
            ? (TsgColors.bad, 'No GPS')
            : (accuracy! <= 30 ? TsgColors.good : accuracy! <= 100 ? TsgColors.warn : TsgColors.bad, 'GPS ±${accuracy!.round()} m');
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
      decoration: BoxDecoration(color: c.withValues(alpha: .14), borderRadius: BorderRadius.circular(20), border: Border.all(color: c.withValues(alpha: .4))),
      child: Row(mainAxisSize: MainAxisSize.min, children: [
        _Pulse(color: c, active: searching),
        const SizedBox(width: 6),
        Text(inside == null ? t : '$t · ${inside! ? 'on site' : 'outside area'}', style: TextStyle(color: c, fontSize: 12, fontWeight: FontWeight.w700)),
      ]),
    );
  }
}

class _Pulse extends StatefulWidget {
  final Color color;
  final bool active;
  const _Pulse({required this.color, required this.active});
  @override
  State<_Pulse> createState() => _PulseState();
}

class _PulseState extends State<_Pulse> with SingleTickerProviderStateMixin {
  late final _c = AnimationController(vsync: this, duration: const Duration(milliseconds: 1100))..repeat();
  @override
  void dispose() { _c.dispose(); super.dispose(); }
  @override
  Widget build(BuildContext context) => AnimatedBuilder(
        animation: _c,
        builder: (_, __) => Container(width: 8, height: 8, decoration: BoxDecoration(shape: BoxShape.circle, color: widget.color,
            boxShadow: [BoxShadow(color: widget.color.withValues(alpha: widget.active ? (1 - _c.value) * .8 : .5), blurRadius: 2 + _c.value * 8, spreadRadius: widget.active ? _c.value * 4 : 1)])),
      );
}
