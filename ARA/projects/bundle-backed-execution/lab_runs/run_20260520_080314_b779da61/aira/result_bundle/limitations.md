# Limitations

- The production-local profile executes only explicitly declared local Python tasks.
- No package installation, network access, GPU execution, external datasets, or live model APIs are enabled.
- The runner provides local subprocess isolation and timeout bounds, not a container sandbox.
