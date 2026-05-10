# SkyPilot

Manages cloud GPU resources for training jobs and development sandboxes on AWS.

## Setup

Run `metta install` — it handles AWS credentials, SkyPilot CLI, and authentication automatically.

To verify connectivity:

```bash
uv run sky api info
```

## Accessing the Dashboard

There's a [web dashboard](https://skypilot-api.softmax-research.net/) that displays the status of all clusters and jobs.

## Guides

- [Training Jobs](docs/training.md) — launching, monitoring, and managing training runs
- [Sandboxes](docs/sandbox.md) — persistent GPU dev environments

## Additional Resources

- [SkyPilot Documentation](https://skypilot.readthedocs.io/)
- [AWS Instance Types](https://aws.amazon.com/ec2/instance-types/)
