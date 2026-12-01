import 'package:flutter/material.dart';
import 'package:intl/intl.dart';
import 'package:provider/provider.dart';
import '../models/models.dart';
import '../services/api_service.dart';
import '../services/app_state.dart';
import '../theme/app_theme.dart';
import '../widgets/auth_header.dart';
import 'home_screen.dart';
import 'login_screen.dart';

class SignupScreen extends StatefulWidget {
  const SignupScreen({super.key});

  @override
  State<SignupScreen> createState() => _SignupScreenState();
}

class _SignupScreenState extends State<SignupScreen> {
  final _formKey = GlobalKey<FormState>();
  final _emailCtrl = TextEditingController();
  final _passwordCtrl = TextEditingController();
  final _nameCtrl = TextEditingController();

  List<String> _makes = [];
  List<String> _models = [];
  List<int> _years = [];

  String? _selectedMake;
  String? _selectedModel;
  int? _selectedYear;

  bool _loadingMakes = true;
  bool _loadingModels = false;
  bool _loadingYears = false;
  bool _submitting = false;
  String? _priorityCategory;
  DateTime? _dob;
  String? _gender;
  bool _consent = false;
  String? _error;

  @override
  void initState() {
    super.initState();
    _loadMakes();
  }

  Future<void> _loadMakes() async {
    try {
      final makes = await ApiService.instance.getMakes();
      setState(() {
        _makes = makes;
        _loadingMakes = false;
      });
    } catch (e) {
      setState(() {
        _error = 'Could not reach the backend. Is it running? ($e)';
        _loadingMakes = false;
      });
    }
  }

  Future<void> _onMakeSelected(String make) async {
    setState(() {
      _selectedMake = make;
      _selectedModel = null;
      _selectedYear = null;
      _models = [];
      _years = [];
      _loadingModels = true;
    });
    final models = await ApiService.instance.getModels(make);
    setState(() {
      _models = models;
      _loadingModels = false;
    });
  }

  Future<void> _onModelSelected(String model) async {
    setState(() {
      _selectedModel = model;
      _selectedYear = null;
      _years = [];
      _loadingYears = true;
    });
    final years = await ApiService.instance.getYears(_selectedMake!, model);
    setState(() {
      _years = years;
      _loadingYears = false;
    });
  }

  Future<void> _pickDob() async {
    final now = DateTime.now();
    final picked = await showDatePicker(
      context: context,
      initialDate: _dob ?? DateTime(now.year - 30, now.month, now.day),
      firstDate: DateTime(now.year - 110, now.month, now.day),
      lastDate: DateTime(now.year - 18, now.month, now.day), // accounts are for drivers aged 18+
      helpText: 'Date of birth',
    );
    if (picked != null) setState(() => _dob = picked);
  }

  Future<void> _submit() async {
    if (!_formKey.currentState!.validate()) return;
    final hasDetails = _dob != null || _gender != null;
    if (hasDetails && !_consent) {
      setState(() => _error = 'Tick the box to store your date of birth and gender, or clear them.');
      return;
    }
    if (_selectedMake == null || _selectedModel == null || _selectedYear == null) {
      setState(() => _error = 'Please select your car make, model, and year.');
      return;
    }

    setState(() {
      _submitting = true;
      _error = null;
    });

    try {
      final user = await ApiService.instance.signup(
        email: _emailCtrl.text.trim(),
        password: _passwordCtrl.text,
        fullName: _nameCtrl.text.trim(),
        carMake: _selectedMake!,
        carModel: _selectedModel!,
        carYear: _selectedYear!,
        priorityCategory: _priorityCategory,
        dateOfBirth: _dob,
        gender: _gender,
        personalDataConsent: _consent && (_dob != null || _gender != null),
      );

      if (!mounted) return;
      Provider.of<AppState>(context, listen: false).setUser(user);

      Navigator.of(context).pushReplacement(
        MaterialPageRoute(builder: (_) => const HomeScreen()),
      );
    } catch (e) {
      setState(() => _error = 'Signup failed: $e');
    } finally {
      if (mounted) setState(() => _submitting = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: AppColors.surface,
      body: _loadingMakes
          ? const Center(child: CircularProgressIndicator(color: AppColors.volt))
          : SingleChildScrollView(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  const AuthHeader(
                    title: 'Create your account',
                    subtitle: 'One car profile, real battery data — no guessing',
                  ),
                  Padding(
                    padding: const EdgeInsets.all(AppSpacing.md),
                    child: Form(
                key: _formKey,
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    if (_error != null)
                      Container(
                        margin: const EdgeInsets.only(bottom: AppSpacing.md),
                        padding: const EdgeInsets.all(AppSpacing.sm),
                        decoration: BoxDecoration(
                          color: AppColors.coral.withOpacity(0.1),
                          borderRadius: BorderRadius.circular(AppRadius.sm),
                        ),
                        child: Row(
                          children: [
                            const Icon(Icons.error_outline, color: AppColors.coral, size: 18),
                            const SizedBox(width: 8),
                            Expanded(child: Text(_error!,
                                style: const TextStyle(color: AppColors.coral, fontSize: 13))),
                          ],
                        ),
                      ),
                    TextFormField(
                      controller: _nameCtrl,
                      decoration: const InputDecoration(
                          labelText: 'Full name', prefixIcon: Icon(Icons.person_outline_rounded)),
                      validator: (v) => (v == null || v.isEmpty) ? 'Required' : null,
                    ),
                    const SizedBox(height: AppSpacing.sm),
                    TextFormField(
                      controller: _emailCtrl,
                      decoration: const InputDecoration(
                          labelText: 'Email', prefixIcon: Icon(Icons.mail_outline_rounded)),
                      keyboardType: TextInputType.emailAddress,
                      validator: (v) =>
                          (v == null || !v.contains('@')) ? 'Enter a valid email' : null,
                    ),
                    const SizedBox(height: AppSpacing.sm),
                    TextFormField(
                      controller: _passwordCtrl,
                      decoration: const InputDecoration(
                          labelText: 'Password', prefixIcon: Icon(Icons.lock_outline_rounded)),
                      obscureText: true,
                      validator: (v) =>
                          (v == null || v.length < 6) ? 'At least 6 characters' : null,
                    ),
                    const SizedBox(height: AppSpacing.lg),
                    Row(
                      children: [
                        const Icon(Icons.directions_car_rounded, size: 18, color: AppColors.ink),
                        const SizedBox(width: 6),
                        Text('Your car', style: Theme.of(context).textTheme.titleMedium),
                      ],
                    ),
                    const SizedBox(height: 4),
                    const Text(
                      'We use this once to look up your real battery capacity — '
                      'you never need to enter it yourself.',
                      style: TextStyle(fontSize: 12, color: AppColors.textMuted),
                    ),
                    const SizedBox(height: AppSpacing.sm),
                    DropdownButtonFormField<String>(
                      initialValue: _selectedMake,
                      decoration: const InputDecoration(labelText: 'Make'),
                      items: _makes
                          .map((m) => DropdownMenuItem(value: m, child: Text(m)))
                          .toList(),
                      onChanged: (v) => v == null ? null : _onMakeSelected(v),
                    ),
                    const SizedBox(height: AppSpacing.sm),
                    DropdownButtonFormField<String>(
                      initialValue: _selectedModel,
                      decoration: InputDecoration(
                        labelText: 'Model',
                        suffixIcon: _loadingModels
                            ? const Padding(
                                padding: EdgeInsets.all(12),
                                child: SizedBox(
                                  width: 16,
                                  height: 16,
                                  child: CircularProgressIndicator(strokeWidth: 2, color: AppColors.volt),
                                ),
                              )
                            : null,
                      ),
                      items: _models
                          .map((m) => DropdownMenuItem(value: m, child: Text(m)))
                          .toList(),
                      onChanged: _selectedMake == null
                          ? null
                          : (v) => v == null ? null : _onModelSelected(v),
                    ),
                    const SizedBox(height: AppSpacing.sm),
                    DropdownButtonFormField<int>(
                      initialValue: _selectedYear,
                      decoration: InputDecoration(
                        labelText: 'Year',
                        suffixIcon: _loadingYears
                            ? const Padding(
                                padding: EdgeInsets.all(12),
                                child: SizedBox(
                                  width: 16,
                                  height: 16,
                                  child: CircularProgressIndicator(strokeWidth: 2, color: AppColors.volt),
                                ),
                              )
                            : null,
                      ),
                      items: _years
                          .map((y) => DropdownMenuItem(value: y, child: Text('$y')))
                          .toList(),
                      onChanged: _selectedModel == null
                          ? null
                          : (v) => setState(() => _selectedYear = v),
                    ),
                    const SizedBox(height: AppSpacing.lg),
                    Row(
                      children: [
                        const Icon(Icons.person_outline_rounded, size: 18, color: AppColors.ink),
                        const SizedBox(width: 6),
                        Text('About you (optional)', style: Theme.of(context).textTheme.titleMedium),
                      ],
                    ),
                    const SizedBox(height: 4),
                    const Text(
                      'Used for anonymous usage statistics only. It is never used for prices, '
                      'priority or station recommendations.',
                      style: TextStyle(fontSize: 12, color: AppColors.textMuted),
                    ),
                    const SizedBox(height: AppSpacing.sm),
                    InkWell(
                      onTap: _pickDob,
                      borderRadius: BorderRadius.circular(AppRadius.sm),
                      child: InputDecorator(
                        decoration: InputDecoration(
                          labelText: 'Date of birth',
                          prefixIcon: const Icon(Icons.cake_outlined),
                          suffixIcon: _dob == null
                              ? const Icon(Icons.calendar_today_rounded, size: 18)
                              : IconButton(
                                  icon: const Icon(Icons.close_rounded, size: 18),
                                  onPressed: () => setState(() => _dob = null),
                                ),
                        ),
                        child: Text(
                          _dob == null ? 'Not provided' : DateFormat('d MMM yyyy').format(_dob!),
                          style: TextStyle(color: _dob == null ? AppColors.textMuted : AppColors.ink),
                        ),
                      ),
                    ),
                    const SizedBox(height: AppSpacing.sm),
                    DropdownButtonFormField<String?>(
                      initialValue: _gender,
                      decoration: const InputDecoration(
                          labelText: 'Gender', prefixIcon: Icon(Icons.wc_rounded)),
                      items: const [
                        DropdownMenuItem<String?>(value: null, child: Text('Prefer not to say')),
                        DropdownMenuItem<String?>(value: 'female', child: Text('Female')),
                        DropdownMenuItem<String?>(value: 'male', child: Text('Male')),
                        DropdownMenuItem<String?>(value: 'non_binary', child: Text('Non-binary')),
                      ],
                      onChanged: (v) => setState(() => _gender = v),
                    ),
                    if (_dob != null || _gender != null)
                      CheckboxListTile(
                        value: _consent,
                        onChanged: (v) => setState(() => _consent = v ?? false),
                        controlAffinity: ListTileControlAffinity.leading,
                        contentPadding: EdgeInsets.zero,
                        activeColor: AppColors.volt,
                        title: const Text(
                          'I agree to my date of birth and gender being stored with my account',
                          style: TextStyle(fontSize: 13, fontWeight: FontWeight.w600),
                        ),
                        subtitle: const Text(
                          'You can remove them at any time from the home screen.',
                          style: TextStyle(fontSize: 12, color: AppColors.textMuted),
                        ),
                      ),
                    const SizedBox(height: AppSpacing.md),
                    Text('Priority access (optional)', style: Theme.of(context).textTheme.titleMedium),
                    const SizedBox(height: 4),
                    const Text(
                      'Station suggestions will prioritise the closest reliable option '
                      'over the cheapest one.',
                      style: TextStyle(fontSize: 12, color: AppColors.textMuted),
                    ),
                    const SizedBox(height: AppSpacing.sm),
                    DropdownButtonFormField<String?>(
                      initialValue: _priorityCategory,
                      decoration: const InputDecoration(labelText: 'None'),
                      items: [
                        const DropdownMenuItem<String?>(value: null, child: Text('None')),
                        ...PriorityCategory.labels.entries.map(
                          (e) => DropdownMenuItem<String?>(value: e.key, child: Text(e.value)),
                        ),
                      ],
                      onChanged: (v) => setState(() => _priorityCategory = v),
                    ),
                    const SizedBox(height: AppSpacing.sm),
                    ElevatedButton(
                      onPressed: _submitting ? null : _submit,
                      child: _submitting
                          ? const SizedBox(
                              width: 20,
                              height: 20,
                              child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white),
                            )
                          : const Text('Create account'),
                    ),
                    const SizedBox(height: AppSpacing.sm),
                    TextButton(
                      onPressed: () => Navigator.of(context).push(
                        MaterialPageRoute(builder: (_) => const LoginScreen()),
                      ),
                      child: const Text('Already have an account? Log in'),
                    ),
                  ],
                ),
                    ),
                  ),
                ],
              ),
            ),
    );
  }
}
