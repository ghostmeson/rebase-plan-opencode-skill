# Fixtures

The unit tests create temporary git repositories with `tempfile.TemporaryDirectory`
and `git init`; they do not depend on checked-in repositories. Static plan
fixtures belong here when a test needs a stable document body.
