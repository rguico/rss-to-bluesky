# Repository Guidelines

This directory has no source files, build configuration, or Git history yet. The following conventions are recommendations for the first implementation of RSS to Bluesky.

## Project Structure

Keep application code in `src/` and tests in `tests/`. Store small sample feeds in `tests/fixtures/`. Separate feed parsing, post formatting, and Bluesky publishing so contributors can test each step independently. Keep the decision to publish an item separate from the network request that sends it.

## Development Commands

No build, run, lint, or test commands are configured yet. When adding the first runnable version, document the required runtime, dependency installation, and exact commands in `README.md`. Include a local example that reads a fixture and previews the resulting post without contacting Bluesky.

## Coding Style

Use the chosen language’s standard formatter and default indentation. Check in formatter and linter configuration when introducing those tools. Use descriptive names that distinguish a feed entry’s identifier from its article URL and the resulting Bluesky post identifier.

## Testing

Choose a test framework with the first implementation. Name tests after observable behavior, such as `skips_previously_published_entry`. Cover malformed feeds, missing fields, duplicate entries, and failed publishing attempts. Simulate Bluesky responses so the suite can run without credentials. No coverage threshold is configured.

## Commits and Pull Requests

Use short, imperative commit subjects such as `Skip duplicate feed entries`. In pull requests, describe the behavior change, link related issues, and list the checks you ran. For formatting changes, include sample feed input and the expected post text.

## Credentials

Keep credentials out of source files, fixtures, and logs. Document required environment variables with placeholder values and ignore local secrets files before adding credentials.
