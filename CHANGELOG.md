# Changelog

## Hardening (2026-11)

### Fixed
- One professional could be shown another's profile; category pages returned each other's results (shared cache keys).
- Public default signing keys, default admin password shown on the login page and reset on every start.
- Debug mode on a public interface by default.
- Past and duplicate bookings; closing unfinished jobs; rewriting ratings.
- Deleting a professional with requests crashed.
- Reports and CSV exports did not neutralise user input.
- The rating did not appear in the table until reload.
- The scheduled monthly report covered the month that had just started.

### Changed
- Passwords need 8 characters. Login no longer says whether an email exists.
- The professional summary is no longer cached.
- Delete any old local `hsa.db`: a unique index was added.

### Added
- Optional email notifications, tests, Docker Compose, CI, demo seed script.
