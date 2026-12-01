# Live test for the signup / access release

Needs the API running and some real stations imported (see the main README), then:

    python tests/live_signup_and_access.py fyp595.db

It checks 24 things: optional date of birth / gender rules and consent, bcrypt password hashing,
restricted public stations ("Accès réservé"), the queue-booking rules for priority drivers, and that
gender / date of birth never change a suggestion, a price or a booking outcome.

To also test the in-place upgrade of an old database, start from a database whose `users` table has no
`priority_category`, `date_of_birth`, `gender` columns and contains a `legacy@example.fr` account with a
plain-text password `oldpass1`; start the API on it and run the test. Otherwise the legacy checks are skipped.

Status when this was written: all checks passed with the model code stubbed (PyTorch could not be
installed in the build sandbox). The ML code was not touched in this release.
