import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../data/api_client.dart';
import '../state/app_state.dart';
import '../theme.dart';
import '../widgets/fx.dart';
import '../widgets/common.dart';

class LoginScreen extends StatefulWidget {
  const LoginScreen({super.key});
  @override
  State<LoginScreen> createState() => _LoginScreenState();
}

class _LoginScreenState extends State<LoginScreen> {
  final _id = TextEditingController();
  final _pw = TextEditingController();
  bool _busy = false, _hide = true, _checking = false;
  bool? _serverOk;
  String? _error;

  Future<void> _login() async {
    if (_id.text.trim().isEmpty || _pw.text.isEmpty) return;
    setState(() { _busy = true; _error = null; });
    try {
      await context.read<AppState>().login(_id.text.trim(), _pw.text);
    } catch (e) {
      setState(() => _error = e.toString());
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _editServer() async {
    final c = TextEditingController(text: ApiClient.instance.server);
    final v = await showDialog<String>(context: context, builder: (ctx) => AlertDialog(
      title: const Text('Server address'),
      content: TextField(controller: c, keyboardType: TextInputType.url, decoration: const InputDecoration(hintText: 'https://xxxx.trycloudflare.com')),
      actions: [
        TextButton(onPressed: () => Navigator.pop(ctx, ''), child: const Text('Reset to default')),
        FilledButton(onPressed: () => Navigator.pop(ctx, c.text), child: const Text('Save')),
      ],
    ));
    if (v == null) return;
    await ApiClient.instance.setServer(v);
    setState(() => _checking = true);
    final err = await ApiClient.instance.checkServer();
    if (!mounted) return;
    setState(() { _checking = false; _serverOk = err == null; });
    if (err == null) { showInfo(context, 'Connected to the server'); } else { showError(context, err); }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      body: GlowBackground(child: SafeArea(
        child: Center(
          child: SingleChildScrollView(
            padding: const EdgeInsets.all(24),
            child: Column(children: [
              const TsgLogo(size: 64),
              const SizedBox(height: 18),
              const GradientText('TSG Auditor', style: TextStyle(fontSize: 28, fontWeight: FontWeight.w800, letterSpacing: -.5)),
              const SizedBox(height: 4),
              const Text('Smart field audits · Total Solutions Group', style: TextStyle(color: TsgColors.muted)),
              const SizedBox(height: 28),
              if (ApiClient.instance.isEmulatorDefault) Padding(padding: const EdgeInsets.only(bottom: 14), child: GlassCard(glow: TsgColors.warn, onTap: _editServer,
                  child: const Row(children: [
                    Icon(Icons.dns_outlined, color: TsgColors.warn), SizedBox(width: 12),
                    Expanded(child: Text('First, set the server address that TSG gave you (it starts with https://).', style: TextStyle(fontWeight: FontWeight.w600))),
                    Icon(Icons.chevron_right),
                  ]))),
              GlassCard(padding: const EdgeInsets.all(20), child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
                if (_error != null) Padding(padding: const EdgeInsets.only(bottom: 12),
                    child: Text(_error!, style: const TextStyle(color: TsgColors.bad))),
                TextField(controller: _id, keyboardType: TextInputType.emailAddress, autofillHints: const [AutofillHints.username],
                    decoration: const InputDecoration(labelText: 'Mobile number, email or auditor ID', prefixIcon: Icon(Icons.person_outline))),
                const SizedBox(height: 12),
                TextField(controller: _pw, obscureText: _hide, onSubmitted: (_) => _login(), autofillHints: const [AutofillHints.password],
                    decoration: InputDecoration(labelText: 'Password', prefixIcon: const Icon(Icons.lock_outline),
                        suffixIcon: IconButton(icon: Icon(_hide ? Icons.visibility : Icons.visibility_off), onPressed: () => setState(() => _hide = !_hide)))),
                const SizedBox(height: 18),
                FilledButton(onPressed: _busy ? null : _login, child: _busy ? const SizedBox(height: 22, width: 22, child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white)) : const Text('Log in')),
                TextButton(onPressed: () => Navigator.push(context, MaterialPageRoute(builder: (_) => const ForgotPasswordScreen())), child: const Text('Forgot password?')),
                TextButton.icon(
                    icon: _checking ? const SizedBox(width: 16, height: 16, child: CircularProgressIndicator(strokeWidth: 2))
                        : Icon(_serverOk == null ? Icons.dns_outlined : _serverOk! ? Icons.cloud_done_outlined : Icons.cloud_off, size: 18,
                            color: _serverOk == null ? TsgColors.muted : _serverOk! ? TsgColors.good : TsgColors.bad),
                    label: Text('Server: ${ApiClient.instance.server}', overflow: TextOverflow.ellipsis),
                    style: TextButton.styleFrom(foregroundColor: TsgColors.muted), onPressed: _editServer),
              ])),
            ]),
          ),
        ),
      )),
    );
  }
}

class ForgotPasswordScreen extends StatefulWidget {
  const ForgotPasswordScreen({super.key});
  @override
  State<ForgotPasswordScreen> createState() => _ForgotPasswordScreenState();
}

class _ForgotPasswordScreenState extends State<ForgotPasswordScreen> {
  final _id = TextEditingController(), _token = TextEditingController(), _pw = TextEditingController();
  bool _sent = false, _busy = false;

  Future<void> _run(Future<void> Function() f) async {
    setState(() => _busy = true);
    try { await f(); } catch (e) { if (mounted) showError(context, e); } finally { if (mounted) setState(() => _busy = false); }
  }

  @override
  Widget build(BuildContext context) {
    final api = ApiClient.instance;
    return Scaffold(
      appBar: AppBar(title: const Text('Reset password')),
      body: ListView(padding: const EdgeInsets.all(20), children: [
        if (!_sent) ...[
          const Text('Enter your registered mobile number or email. We will send you a reset code.'),
          const SizedBox(height: 12),
          TextField(controller: _id, decoration: const InputDecoration(labelText: 'Mobile number or email')),
          const SizedBox(height: 16),
          FilledButton(onPressed: _busy ? null : () => _run(() async {
            final r = await api.post('/auth/forgot-password', {'identifier': _id.text.trim()});
            if (r['dev_reset_token'] != null) _token.text = r['dev_reset_token'];
            setState(() => _sent = true);
            if (context.mounted) showInfo(context, r['message']);
          }), child: const Text('Send reset code')),
        ] else ...[
          TextField(controller: _token, decoration: const InputDecoration(labelText: 'Reset code')),
          const SizedBox(height: 12),
          TextField(controller: _pw, obscureText: true, decoration: const InputDecoration(labelText: 'New password (letters and numbers, 8+)')),
          const SizedBox(height: 16),
          FilledButton(onPressed: _busy ? null : () => _run(() async {
            await api.post('/auth/reset-password', {'token': _token.text.trim(), 'new_password': _pw.text});
            if (!context.mounted) return;
            showInfo(context, 'Password updated. Please log in.');
            Navigator.pop(context);
          }), child: const Text('Update password')),
        ],
      ]),
    );
  }
}
