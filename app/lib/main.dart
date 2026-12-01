import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import 'services/app_state.dart';
import 'screens/signup_screen.dart';
import 'theme/app_theme.dart';

void main() {
  runApp(const FYP595App());
}

class FYP595App extends StatelessWidget {
  const FYP595App({super.key});

  @override
  Widget build(BuildContext context) {
    return ChangeNotifierProvider(
      create: (_) => AppState(),
      child: MaterialApp(
        title: 'Evrance — EV Charging France',
        theme: buildAppTheme(),
        home: const SignupScreen(),
      ),
    );
  }
}
