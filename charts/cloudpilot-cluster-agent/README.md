# The chart of the CloudPilot outbound agent

The agent runs **inside** the cluster and only makes **outbound**
connections: it reads the cluster through the Kubernetes API and pushes
the inventory to CloudPilot. It listens on no port and needs no inbound
route.

## What the chart creates

| Object | Why |
| --- | --- |
| `Deployment` | one replica, no `hostNetwork`, no `Service`, no `Ingress` |
| `ServiceAccount` | the identity that reads the cluster |
| `ClusterRole` | the **read-only** rules of the reader of CloudPilot, plus `eks.amazonaws.com` and `cloud.google.com` |
| `ClusterRoleBinding` | binds the ServiceAccount of the agent to that ClusterRole |
| `NetworkPolicy` | optional, egress of HTTPS and of DNS |

The chart **never** creates a `Secret` with a value: the credential of the
agent belongs to the CloudPilot UI and is mounted as a file
(`credential.existingSecret`).

## The values

| Value | What it is |
| --- | --- |
| `image.digest` | the digest of the image: the image is referenced **by digest**, never by a tag |
| `cluster.id` | the id of the cluster as CloudPilot registered it (ARN in EKS, ARM id in AKS, URL in GKE) |
| `cloudpilot.url` | the base URL of the CloudPilot API |
| `credential.existingSecret` | the Secret that already carries the credential |
| `interval` | seconds between two collections, between 60 and 300 |
| `proxy.*` | the outbound proxy, through `HTTPS_PROXY` and `NO_PROXY` |
| `tls.caSecret` | the Secret that carries the CA of the CloudPilot API, for a private CA |
| `networkPolicy.enabled` | the optional egress policy |

## The install

``bash
helm install cloudpilot-cluster-agent oci://ghcr.io/efcunha/charts/cloudpilot-cluster-agent \\
  --version 0.1.1 \\
  --namespace cloudpilot-system --create-namespace \\
  --set image.digest=sha256:<digest> \\
  --set cluster.id=<the id of the cluster> \\
  --set cloudpilot.url=https://<the api of CloudPilot> \\
  --set credential.existingSecret=cloudpilot-agent-credential
``

## The removal

``bash
helm uninstall cloudpilot-cluster-agent --namespace cloudpilot-system
``

The uninstall removes the Deployment, the ServiceAccount, the ClusterRole
and the ClusterRoleBinding. The Secret of the credential is **not** owned
by the chart and stays in the cluster.
