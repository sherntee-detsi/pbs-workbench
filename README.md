# PBS Workbench: interactive PBS jobs and optional SSH

PBS Workbench starts a PBS job, optionally with an Apptainer instance. SSH can
be disabled, enabled with the system sshd on the compute node or inside the
container (Simple SSH), or enabled with a restricted server inside the
container (Container SSH).

The previous documentation is available in [README.legacy.md](README.legacy.md).

## Prerequisites

- On the cluster: PBS commands, a shared writable home directory, and Python
  3.12 or newer for `job`. Container profiles also need Apptainer available
  through `module load apptainer`.
- On your computer: an SSH client, and optionally VS Code with the
  [Remote - SSH extension](https://marketplace.visualstudio.com/items?itemName=ms-vscode-remote.remote-ssh).
- Simple SSH requires Python 3 and `nc` on the login node. Compute-node mode
  also requires `/usr/sbin/sshd` on the node; container mode requires
  `/usr/bin/python3`, `/usr/sbin/sshd`, and `/run/sshd` in the image.
- Container SSH requires SSH access from your computer through the login node
  to the allocated compute node. The compute-node SSH server must allow TCP
  forwarding.
- The [VS Code Linux requirements](https://code.visualstudio.com/docs/remote/linux)
  must be met, including by the compute node's kernel (`uname -r`).

Container SSH uses your cluster account's `~/.ssh/authorized_keys`. Ensure it
contains the public key used by your local SSH client, and that your home
directory, `~/.ssh`, and `authorized_keys` satisfy OpenSSH `StrictModes`.
For example, on the cluster:

```sh
chmod 700 ~/.ssh
chmod 600 ~/.ssh/authorized_keys
```

If you do not already have a key, generate one locally with `ssh-keygen` and
install its **public** key in the cluster account's `authorized_keys` using
your site's approved procedure. Never copy the private key to the cluster.

## 1. Install PBS Workbench

On the cluster login node, install with [uv](https://docs.astral.sh/uv/):

```sh
uv tool install git+https://github.com/sherntee-detsi/pbs-workbench.git
```

Alternatively, install from a checkout with `pipx install .`. Ensure `job`
is on your `PATH`. If updating an existing uv installation, run
`uv tool upgrade job`.

## 2. Configure access to compute nodes (Container SSH only)

On your computer, configure SSH to reach compute nodes through the cluster
login node. Adapt this example to your site's actual login hostname, username,
compute-node hostname pattern, and identity:

```sshconfig
Host cluster-login
    HostName login.example.org
    User YOUR_USERNAME
    IdentityFile ~/.ssh/id_ed25519

Host compute-*
    User YOUR_USERNAME
    ProxyJump cluster-login
    IdentityFile ~/.ssh/id_ed25519
```

Save this in your local `~/.ssh/config`. The compute-node `Host` pattern must
match the hostname shown by the job monitor. Confirm that SSH to the allocated
node works with your site's authentication requirements. The generated
Container SSH configuration uses a separate `ProxyCommand` to forward through
this compute-node connection. Simple SSH users can skip this step.

## 3. Configure and start a job

On the login node, run:

```sh
job profile
```

In **Job**, choose the PBS queue with left/right and set the requested
resources. For a new profile, `PBS_WORKBENCH_DEFAULT_QUEUE` selects the
default queue if PBS reports it; when unset, `juptq` is preferred. If the
preferred queue is unavailable, the first alphabetical queue is selected.
Saved profiles retain their queue. Optional Jobfs and Storage entries are
under **Advanced**. In **Container**, choose an SSH mode:

- **Off** disables SSH.
- **Simple (compute node)** starts the system OpenSSH server on the compute
  node. It does not require an image; if an image is configured, SSH still
  connects to the compute node, not the container. Create the host key on the
  cluster with `ssh-keygen -t rsa -f ~/.ssh/id_rsa` if it does not exist, and
  install your local public key in `~/.ssh/authorized_keys` using your site's
  approved procedure. The login node needs `nc` and `job` available for
  non-interactive SSH commands.
- **Simple (container)** starts the image's system OpenSSH server inside the
  Apptainer instance. It requires an image with `/usr/bin/python3`,
  `/usr/sbin/sshd`, `/run/sshd`, a usable account for your cluster user, and
  the shared home directory. It uses the same host key and authorized-keys
  files as compute-node Simple SSH. Container network isolation such as
  `--net` may prevent the login node from reaching its port.
- **Container (VS Code)** runs the restricted SSH server inside the container
  and requires an image. Container SSH uses your cluster account's
  `~/.ssh/authorized_keys`; ensure it and its parent directories satisfy
  OpenSSH `StrictModes`.

When using SSH, ensure `~/.ssh/authorized_keys` contains the public key used by
your local SSH client. Never copy the private key to the cluster.
For example:

```sh
chmod 700 ~/.ssh
chmod 600 ~/.ssh/authorized_keys
```

For either container mode, set **Image** to a SIF path accessible on the compute node,
or a registry URI. The available image for this cluster is:

```text
oras://registry.git.dnr.qld.gov.au/hpc-shared-code/cluster-registry:test-vscode-latest
```

Leave **Flags** empty unless your site or image requires additional Apptainer
options. Flags use shell-style quoting, but shell variables are not expanded.

The compute node must be able to access the registry and any required
credentials when using a URI. If it cannot, pull the image to shared storage
using your site's approved procedure and use the SIF path instead.

Start the default profile:

```sh
job start
```

For a named profile use `job profile NAME` and `job start NAME`. Wait for the
monitor to report that the job is running. Select **Leave Running In
Background** to close the monitor without ending the job and print its job ID.
`Ctrl+C` also closes the monitor. Reopen it with `job monitor`.

## 4. Connect with Simple SSH

This connects to the compute node for **Simple (compute node)** or to the
container for **Simple (container)**. On the cluster, create the RSA host key with
`ssh-keygen -t rsa -f ~/.ssh/id_rsa` if it does not already exist. Configure a
local SSH access to the cluster login node, then enable the desired Simple SSH
mode in the profile. After starting the job, run this on the login node:

```sh
job ssh-config --simple
```

Copy the printed `Host pbs-workbench` block into your **local**
`~/.ssh/config`, before any general `Host *` rule. Verify the compute-node host
key on first connection against `ssh-keygen -lf ~/.ssh/id_rsa.pub` on the
cluster. Connect to `pbs-workbench` with SSH or VS Code Remote-SSH. The
`ProxyCommand` uses only the profile name, for example
`ssh -T login "job proxy default"`, and discovers its current node
and port on each connection. Reuse the block for subsequent jobs using that
profile. The proxy refuses to connect unless exactly one running workbench
matches the profile and Simple SSH is ready. Both Simple SSH modes are
supported; restricted Container SSH configuration remains job-specific.
The login hostname is detected from the machine running `job ssh-config`,
using only the part before the first period.
Ensure your local SSH configuration supplies the cluster username and identity
for that hostname. If it is not reachable from your computer, replace it in
the generated block with your site's public login hostname or local SSH alias.

Simple SSH uses the image or compute node's system sshd defaults, not the
restricted Container SSH configuration. The server listens on all interfaces
in its network namespace, so other users who can reach the port may reach it.
Authentication, PAM, forwarding and other policies depend on sshd defaults.
Confirm that this is permitted with your cluster administrator and that SSH
sessions remain in the PBS cgroup.

## 5. Connect VS Code with Container SSH

On the login node, while the job is running:

```sh
job ssh-config
```

Copy the output into your **local** `~/.ssh/config`, before any general
`Host *` rules. It defines `Host pbs-workbench` with the job's current port,
host-key alias and compute-node proxy. If your local key is not selected
automatically, add an `IdentityFile` line to that block. Do not copy the
example compute-node rule over the generated block.

In VS Code, run **Remote-SSH: Connect to Host...** and select
`pbs-workbench`. On the first connection, compare the SSH host-key
fingerprint in the prompt with the fingerprint printed by `job ssh-config`
before accepting it. VS Code installs its server into the writable home
directory bound into the container. If the compute node cannot download it,
configure Remote-SSH's local-download fallback.

The job port and compute node may change each time. After starting a new job,
run `job ssh-config` again and replace the old local `Host pbs-workbench`
block. The existing companion extension's compute-node connection is not
automatically redirected into the container.

## 6. Finish or troubleshoot

Run `job end` or `job stop` on the login node to end the job. The monitor also displays a
command for an interactive Apptainer shell once the instance is ready.

If SSH does not become ready, check the PBS job output in
`~/pbs-workbench/logs/`, the SSH host key and `authorized_keys` permissions.
For Container SSH, also check image and registry access and the `apptainer`
module. If SSH fails after readiness, check compute-node connectivity, port
forwarding and the local identity. Network isolation or conflicting bind flags
can prevent Container SSH from working.

Container SSH listens only on the compute node's loopback interface and uses
public-key authentication, but other users on that node can reach the
listener. Its unprivileged SSH server runs with **`UsePAM no`** and therefore
does not enforce the host's PAM/MFA or session policies. Confirm this is
permitted with your cluster administrator, and verify that the SSH session and
VS Code processes remain in the job's PBS cgroup. Real PBS and VS Code
integration has not yet been verified on the target cluster.

## Building or customizing the image

The provided [definition file](containers/vscode.def) builds a Debian image:

```sh
apptainer build --fakeroot vscode.sif containers/vscode.def
```

Use a cluster-supported build method if fakeroot is unavailable. A custom
image needs Python 3 at `/usr/bin/python3`, OpenSSH server at `/usr/sbin/sshd`,
`ssh-keygen`, `/run/sshd`, Bash, tar, curl or wget, compatible glibc and
libstdc++, and the job user's account and login shell. `$HOME` is explicitly
bound into the instance when container SSH is enabled. Apptainer uses the
host kernel.
