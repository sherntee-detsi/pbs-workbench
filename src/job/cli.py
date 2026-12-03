import os

os.environ["TYPER_USE_RICH"] = "0"
import typer
from click.shell_completion import CompletionItem

from job.api import api_app

app = typer.Typer()

app.add_typer(api_app, name="api")


def version_callback(value: bool):
    if value:
        from importlib.metadata import version

        print(version("job"))
        raise typer.Exit()


# sys.tracebacklimit = 0
@app.callback(invoke_without_command = True)
def job(
    ctx: typer.Context,
    version: bool = typer.Option(
        None,
        "--version",
        callback=version_callback,
        is_eager=True,
        help="Show version and exit.",
    ),
):
    """PBS Workbench - Interactive PBS Job Management

    \b
    Examples:
      job start            Start with default profile
      job start myprofile  Start with a specific profile
      job monitor          Monitor the running workbench
    """
    if ctx.invoked_subcommand is None:
        print(ctx.get_help())


def complete_profiles(ctx, param, incomplete):
    from job import places as pl

    profiles_dir = pl.profile_folder()
    profiles = os.listdir(profiles_dir)

    return [
        CompletionItem(p.rsplit(".", 1)[0])
        for p in profiles
        if p.startswith(incomplete)
    ]


@app.command()
def start(profile: str = typer.Argument("default", shell_complete=complete_profiles)):
    """Start a new PBS workbench"""
    from job import workbench as wb
    from job import monitor as mon

    current = wb.workbench_current()
    if current is not None:
        print("Workbench already running")
        return
    workbench_file = wb.workbench_start(profile)
    mon.monitor(workbench_file)


@app.command()
def monitor():
    """Monitor the current running workbench"""
    from job import workbench as wb
    from job import monitor as mon

    current = wb.workbench_current()
    if current is None:
        print("No workbench runnning.")
        return

    current = current[0]

    mon.monitor(current)


@app.command("ssh-config")
def ssh_config(simple: bool = typer.Option(
    False, "--simple", help="Print Simple SSH configuration using this machine's hostname."
)):
    import re
    import socket
    from job import workbench as wb
    from job import pbsqueue as q

    current = wb.workbench_current()
    if not current:
        typer.echo("No workbench running.", err=True)
        raise typer.Exit(1)
    workbench_file = current[0]
    job_id = wb.get_job_id(workbench_file)
    info = q.info(job_id)
    simple_ssh = wb.running_simple_ssh(workbench_file, job_id) if info["state"] == "R" else None
    if simple and not simple_ssh:
        typer.echo("Simple SSH is not ready or is not enabled.", err=True)
        raise typer.Exit(1)
    if simple_ssh:
        login = socket.getfqdn().split(".", 1)[0]
        user = os.environ.get("USER", "")
        hostname = info["hostname"]
        if (
            not re.fullmatch(r"[a-zA-Z0-9._-]+", user)
            or not re.fullmatch(r"[a-zA-Z0-9._-]+", hostname)
            or hostname.startswith("-")
        ):
            typer.echo("Cannot create SSH config: invalid user or compute hostname.", err=True)
            raise typer.Exit(1)
        if not re.fullmatch(r"[A-Za-z0-9._@-]+", login) or login.startswith("-"):
            typer.echo("Cannot create SSH config: invalid login SSH host.", err=True)
            raise typer.Exit(1)
        profile = wb.workbench_profile(workbench_file, info)
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", profile):
            typer.echo("Cannot create SSH config: invalid profile name.", err=True)
            raise typer.Exit(1)
        print("# Verify the compute-node host key against ~/.ssh/id_rsa.pub on the cluster.")
        print("Host pbs-workbench")
        print("    HostName pbs-workbench")
        print(f"    User {user}")
        print(f"    HostKeyAlias pbs-workbench-simple-{login}")
        print(f'    ProxyCommand ssh -T {login} "job proxy {profile}"')
        return
    ssh_info = wb.running_container_ssh(workbench_file, job_id) if info["state"] == "R" else None
    if not ssh_info:
        typer.echo("SSH is not ready or is not enabled.", err=True)
        raise typer.Exit(1)
    user = os.environ.get("USER", "")
    hostname = info["hostname"]
    if not re.fullmatch(r"[a-zA-Z0-9._-]+", user) or not re.fullmatch(r"[a-zA-Z0-9._-]+", hostname):
        typer.echo("Cannot create SSH config: invalid user or compute hostname.", err=True)
        raise typer.Exit(1)
    print(f'# Verify the container host key: {ssh_info["fingerprint"]}')
    print("Host pbs-workbench")
    print("    HostName 127.0.0.1")
    print(f'    Port {ssh_info["port"]}')
    print(f"    User {user}")
    print(f'    HostKeyAlias {ssh_info["host_key_alias"]}')
    print(f"    ProxyCommand ssh -W %h:%p {user}@{hostname}")


@app.command()
def proxy(profile: str, job_id: str = typer.Argument(None, hidden=True)):
    """Proxy a Simple SSH connection from the login node."""
    import re
    from job import places as ps
    from job import pbsqueue as q
    from job import workbench as wb

    try:
        if job_id is not None:
            # Keep previously generated job-specific SSH configurations working.
            marker = os.path.realpath(profile)
            if (
                os.path.dirname(marker) != os.path.realpath(ps.workbench_dir())
                or not re.fullmatch(r"[0-9]+", os.path.basename(marker))
                or not re.fullmatch(r"[A-Za-z0-9._-]+", job_id)
            ):
                raise RuntimeError("Invalid workbench or job identifier for SSH proxy.")
            info = q.info(job_id)
        else:
            if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", profile):
                raise RuntimeError("Invalid profile name for SSH proxy.")
            marker, job_id, info = wb.running_profile(profile)
        endpoint = wb.running_simple_ssh(marker, job_id)
        if not endpoint:
            raise RuntimeError("Simple SSH is not ready for this job.")
    except RuntimeError as error:
        typer.echo(str(error), err=True)
        raise typer.Exit(1) from error
    hostname = info["hostname"]
    if (
        info["state"] != "R"
        or not re.fullmatch(r"[A-Za-z0-9._-]+", hostname)
        or hostname.startswith("-")
    ):
        typer.echo("Simple SSH job is not running on a valid compute node.", err=True)
        raise typer.Exit(1)
    os.execvp("nc", ["nc", hostname, str(endpoint["port"])])


@app.command()
def list():
    """List running workbenches"""
    from job import workbench as wb

    running = [os.path.basename(file) for file in wb.workbench_list()]
    print("\n".join(running))


@app.command("stop")
@app.command()
def end():
    """Stop the current running workbench"""
    from job import workbench as wb

    current = wb.workbench_current()
    if current is None:
        print("No workbench runnning.")
        wb.workbench_files_clean()
        return

    current = current[0]
    try:
        wb.workbench_stop(current)
    except RuntimeError as e:
        print(e)
    wb.workbench_files_clean()


@app.command()
def profile(profile: str = typer.Argument("default", shell_complete=complete_profiles)):
    """Create or modify a job profile interactively"""
    import json
    from copy import deepcopy
    from job import workbench as wb
    from job import profile_editor
    from job import pbsqueue as q

    profile_file = wb.get_profile(profile)
    if profile_file is None:
        profile_file = wb.get_profile(profile, format="sh")
        if profile_file is not None:
            config = wb.parse_old_profile(profile_file)
        else:
            config = deepcopy(profile_editor.DEFAULT_CONFIG)

        config["name"] = profile
    else:
        with open(profile_file, "r") as f:
            config = json.load(f, parse_int=lambda x: str(x))
    try:
        queues = q.list_queues()
    except RuntimeError as e:
        typer.echo(str(e), err=True)
        raise typer.Exit(1)
    profile_editor.ProfileEditor(config, queues).run()


if __name__ == "__main__":
    app()
