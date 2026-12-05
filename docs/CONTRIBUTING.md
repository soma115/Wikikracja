# Contributing

We welcome contributions! Here's how you can help.

## Reporting Issues

- Use the [GitHub issue tracker](https://github.com/soma115/Wikikracja/issues)
- Include steps to reproduce
- Provide error messages and logs
- Mention your environment (OS, Python version, Docker version, etc.)

## Pull Requests

1. Fork the repository
2. Create a feature branch (`git checkout -b feature/amazing-feature`)
3. Make your changes
4. Run tests (if available)
5. Commit your changes (`git commit -m 'Add amazing feature'`)
6. Push to your fork (`git push origin feature/amazing-feature`)
7. Open a Pull Request

## Development Guidelines

- Define explicit allowlists in Django `ModelForm.Meta.fields` for create/edit views; avoid `fields = '__all__'` so adding a model field does not silently expose it through a form.
- Follow the project's ruff configuration (`pyproject.toml`)
- Run `.venv\Scripts\python.exe -m ruff check .` and `.venv\Scripts\python.exe -m ruff format --check .` before submitting
- Install and enable both commit and push checks: `.venv\Scripts\python.exe -m pip install pre-commit` and `.venv\Scripts\python.exe -m pre_commit install`
- The commit hook runs fast checks; the pre-push hook runs `scripts\run_tests.py --no-playwright` with the Node dependencies installed (`npm ci`). The runner and CI use the same scripts for the regression scan and Tailwind build freshness.
- To include Playwright, run `.venv\Scripts\python.exe scripts\run_tests.py` with the dedicated account and local E2E server described in [Running Tests](DEPLOYMENT_INSTRUCTIONS.md#running-tests). To inspect only the legacy change-aware test selection use `.venv\Scripts\python.exe scripts\pre_push_tests.py --dry-run --files chat\services.py`.
- Add comments for complex logic
- Update documentation for new features
- Test your changes locally before submitting
- Keep commits atomic and well-described
