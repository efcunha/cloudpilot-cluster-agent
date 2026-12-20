"""CloudPilot outbound Kubernetes agent.

The agent runs **inside** the customer cluster and only makes **outbound**
connections: it reads the cluster through the Kubernetes API and pushes the
inventory to CloudPilot. It never listens on a port and it never needs an
inbound route to the CloudPilot.
"""

from __future__ import annotations

__all__ = ["__version__"]

#: Version of the agent, reported on every payload and heartbeat.
__version__ = "0.1.3"
