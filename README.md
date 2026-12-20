# The CloudPilot cluster agent

The **outbound** Kubernetes agent of CloudPilot: it runs inside the
customer cluster, reads the inventory of the cluster and **pushes** it to
CloudPilot. It never listens on a port and never needs an inbound route.

## The isolation

This repository is the isolated public home of the agent. It contains no
file, no script, no internal URL, no host, no account, no secret and no
history of the CloudPilot platform. The only artifact that crosses is the
copy of the wire contract, and the copy is checked by its hash:

- `cloudpilot_cluster_agent/wire.py` is a byte-for-byte copy of the wire
  contract of the platform;
- `CONTRACT.sha256` is the SHA-256 of that copy;
- the test suite compares the two, and the CI never reaches the other
  repository.

The `gitleaks` runs over the **whole history** of this repository before
any push.

## What it collects

| Kind | EKS | AKS | GKE |
| --- | --- | --- | --- |
| `nodes` | `karpenter`, `eks_nodegroup`, `fargate` | `aks_agentpool`, `karpenter` | `gke_nodepool`, `karpenter` |
| `karpenter` | `NodePool`, `NodeClaim`, `EC2NodeClass`, the `NodeClass` of the Auto Mode | `NodePool`, `NodeClaim`, `AKSNodeClass` | `NodePool`, `NodeClaim`, `GCENodeClass` |
| `compute_classes` | - | - | `ComputeClass`, counted by object |
| `usage_*`, `pods`, `namespaces`, `vpa`, `addons` | the same | the same | the same |

The rules of the matrix:

- the version of a CRD is **discovered** (the API server answers it), never
  fixed in the code;
- a CRD the cluster does not serve is an empty list - never an error.
  The payload carries only the objects: the state of the collector travels
  with the heartbeat (`collectors.<kind>.ok`);
- a cluster without the metrics API has **no usage**: `available: false`
  and no item. The absence is never turned into a zero;
- the kinds are independent: the failure of one is a
  `collectors.<kind>.ok=false` in the heartbeat;
- the labels that leave the cluster are only the ones of the governance
  allowlist.

## The install

``bash
helm install cloudpilot-cluster-agent oci://ghcr.io/efcunha/charts/cloudpilot-cluster-agent \
  --version 0.1.3 \
  --namespace cloudpilot-system --create-namespace \
  --set image.digest=sha256:<digest> \
  --set cluster.id=<the id of the cluster> \
  --set cloudpilot.url=https://<the api of CloudPilot> \
  --set credential.existingSecret=cloudpilot-agent-credential
``

The image is referenced **by digest**, never by a tag. The credential
comes from a Secret that already exists: the chart never creates a Secret
with a value.

## The command line

``bash
cloudpilot-cluster-agent \
  --cloudpilot-url https://<the api of CloudPilot> \
  --credential-file /etc/cloudpilot/credential/api-key \
  --cluster-id <the id of the cluster> \
  --interval 120
``

- `--apiserver-url`, `--token-file` and `--ca-file` reach an explicit API
  server, instead of the in-cluster one;
- `--ca-bundle` is the CA of the platform, for a private CA;
- `--once --dry-run` collects once and **prints** the JSON of the contract
  without sending anything.

The exit codes: `0` (the cycle is done), `2` (the configuration), `3` (the
wire contract is not vendored), `4` (the credential was refused), `5` (the
payload does not belong to the cluster of the credential).

## The development

``bash
python -m venv .venv
.venv\\Scripts\\python.exe -m pip install -e ".[dev]"
.venv\\Scripts\\python.exe -m pytest
.venv\\Scripts\\python.exe -m ruff check . --config pyproject.toml
.venv\\Scripts\\python.exe -m mypy -p cloudpilot_cluster_agent --config-file pyproject.toml
``

The CI of the repository runs the tests, ruff, mypy, the lint and the
render of the chart, the kubeconform, the gitleaks over the whole history,
the osv-scanner and the trivy of the image.

## The license

MIT. See [LICENSE](LICENSE).
