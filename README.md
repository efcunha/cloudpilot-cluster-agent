# cloudpilot-cluster-agent

Public repository of the **CloudPilot cluster agent**: the outbound-only Kubernetes
collector that reads a cluster through its API server and sends the snapshot to the
CloudPilot API over an outbound HTTPS connection.

This repository is **deliberately isolated** from the private CloudPilot monorepo
(`cloudpilot-deploy`). It contains only:

* the agent package (`cloudpilot_cluster_agent/`);
* the copy of the wire contract (`cloudpilot_cluster_agent/wire.py`) and its
  `CONTRACT.sha256`;
* the Helm chart (`charts/cloudpilot-cluster-agent/`);
* the tests and the CI (including the signed release).

**No** CloudPilot backend code, script, secret, internal URL, host name or account
name from the monorepo is allowed here. The single artifact that crosses the
boundary is the wire contract, checked by SHA-256 on both sides.

## Status

The repository was created empty by the **AG-0** bootstrap (the agent code, the
image and the chart arrive with the **AG-2** phase). See the project prompt for the
phase order.

## License

MIT - see `LICENSE`.
