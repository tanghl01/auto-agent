# Production ARA Reproducibility Notes

- Run id: `aira-prod-e48b95b1892c`.
- Reproduce the production smoke with `python3 -m aira agent production-smoke --out <bundle> --json`.
- Validate the ARA production handoff with `python3 -m aira bundles validate <bundle> --profile ara-production --json`.
- ARA dispatch is intentionally limited to `research_lab.yaml` and `aira_result_bundle`.
- The runner profile is `production-local`; package installation, network, GPU, external datasets, and live model calls are disabled.
- Dataset sha256: `8ab77cbae244454d0bb5daa3262efe917e651fb2570a385634903e4997451273`.
- Model config sha256: `ee6d2798c0affe801e4465d6271db5b2bf75f63ff0b4dcdf66fa3890eb083a37`.
- Registry snapshot sha256: `acaefb9963e13aea25fe782f02e2256ac53715236ad3ff99c5ca25fb3ce9651f`.
- The bundle includes production policy, execution trace, evaluation reports, run ledger, and local memory index artifacts.
