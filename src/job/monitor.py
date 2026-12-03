import os
import shlex
import sys
import urwid as uw

from job import pbsqueue as q
from job import format
from job import workbench as wb

palette = [
    ('complete', 'default', 'white'),
    ('normal', 'white', 'default'),
    ('button focus', 'black', 'light gray'),
]

def ProgressTable(rows_data):
    """
    Build a centred progress bar table.

    Args:
        rows_data: list of (label, bar, suffix) tuples where label and suffix
                   are uw.Text widgets and bar is a uw.ProgressBar widget.

    Returns:
        A uw.Padding widget containing a uw.Pile of uw.Columns rows,
        centred at 80% of terminal width.
    """
    LABEL_WIDTH = max(len(r[0].text) for r in rows_data)
    SUFFIX_WIDTH = max(len(r[2].text) for r in rows_data)

    rows = []
    for label, bar, suffix in rows_data:
        rows.append(uw.Columns([
            ('fixed', LABEL_WIDTH, label),
            bar,
            ('fixed', SUFFIX_WIDTH, suffix),
        ]))

    return uw.Padding(uw.Pile(rows), align='center', width=('relative', 80))

class ProgressBarLabel(uw.ProgressBar):
    def __init__(self, normal, complete, current, done, label = ""):
        super().__init__(normal, complete, current, done)
        self.label = label
    def get_text(self):
        text = super().get_text()
        return self.label + " " + text 


STATUS_FRAMES = [' ', '▂', '▃', '▄', '▅', '▆','▇', '█']
TITLE = "PBS Workbench Monitor"
status_widget = uw.Text(f"{TITLE} {STATUS_FRAMES[0]}", align="center")

def start_fill(loop, seconds = 10):
    steps = len(STATUS_FRAMES)
    interval = seconds / steps

    def tick(loop, step):
        status_widget.set_text(f"{TITLE} {STATUS_FRAMES[step]}")
        if step < steps - 1:
            loop.set_alarm_in(interval, tick, step + 1)

    status_widget.set_text(f"{TITLE} {STATUS_FRAMES[0]}")
    loop.set_alarm_in(interval, tick, 1)

def build_ui(info, container_instance=None, ssh_info=None, on_leave=None, simple_ssh_info=None):
    used_secs = info["used"]["walltime"]
    req_secs = info["requested"]["walltime"]
    cpu_pct = info["used"]["cpu"]
    job_id = info["job_id"]
    su = info["su"]
    usage = f"{round(su * used_secs / req_secs)} SU" if su is not None else "unavailable"

    user = os.environ["USER"]
    wd = os.getcwd()

    div = uw.Divider("─")
    
    header = [div, status_widget, div]

    body = []
    
    title = [uw.Text(f"Profile: {info["profile"]}"), uw.Text(f"Job ID: {job_id}"), uw.Text(f"Usage: {usage}")]
    body.extend(title)

    job_status = info["state"]
    hostname = info["hostname"]

    if job_status == "R":
        status = [uw.Text(f"Running on node {hostname}")]
    elif job_status == "Q":
        status = [uw.Text("Waiting for job to run.")]
    elif job_status == "H":
        status = [uw.Text("Job is on hold")]
    else:
        status = [uw.Text("Unknown status")]

    if job_status != "R":
        status.append(uw.Text(info["comment"]))

    body.extend(status)


    if job_status == "R": 
        def command(label, command):
            return [uw.Text(label), uw.Padding(uw.Text(command), left = 3)]

        ssh = [uw.Text("")]
        ssh.extend(command("SSH command:", f"ssh -X {user}@{hostname}"))
        if container_instance:
            join_flag = "--userns " if ssh_info and ssh_info.get("userns") else ""
            remote = f"module load apptainer && apptainer shell {join_flag}{shlex.quote('instance://' + container_instance)}"
            target = shlex.quote(f"{user}@{hostname}")
            ssh.extend(command("Container shell:", f"ssh -t {target} {shlex.quote(remote)}"))
        if ssh_info:
            ssh.append(uw.Text("Container SSH / VS Code: run job ssh-config on the login node."))
        if simple_ssh_info:
            ssh.append(uw.Text("Simple SSH / VS Code: run job ssh-config --simple on the login node."))
        ssh.extend(command("SSH tunnel:", f"ssh -L 8080:127.0.0.1:8080 {user}@{hostname}"))
        ssh.extend(command("Remote-ssh:", f"--remote ssh-remote+{hostname} {wd}"))
        ssh.extend(command("Jupyter Lab:", f"ssh -t -L 8080:127.0.0.1:8080 {user}@{hostname} \"module load jupyterlab/3.4.3-py3.9 && jupyter lab --no-browser --port=8080\"",))
        ssh.extend([uw.Text("")])

        body.extend(ssh)

        used_mem_gb = round(info["used"]["memory"] / 1024**3, 1)
        req_mem_gb = round(info["requested"]["memory"] / 1024**3, 1)
        memory_pre = uw.Text(f"{used_mem_gb}GB ", align = "right")
        memory_bar = ProgressBarLabel("normal", "complete", current = used_mem_gb, done = req_mem_gb, label = "Memory:")
        memory_after = uw.Text(f" {req_mem_gb}GB", align = "left")

        memory_row = (memory_pre, memory_bar, memory_after)
        
 
        walltime_pre = uw.Text(format.secs_to_walltime(used_secs) + " ", align = "right")
        walltime_bar = ProgressBarLabel("normal", "complete", used_secs, req_secs, label = "Progress:")
        walltime_after = uw.Text(" " + format.secs_to_walltime(req_secs - used_secs), align = "left")

        walltime_row = (walltime_pre, walltime_bar, walltime_after)
        
        cpu_row = (uw.Text(" "),
        ProgressBarLabel("normal", "complete", int(cpu_pct), 100, label = "CPU:"),
        uw.Text(" ")
        )

        body.append(ProgressTable([walltime_row, memory_row, cpu_row]))
    
    body = uw.Padding(uw.Pile(body), left = 1, right = 1)

    def leave_running(_):
        if on_leave is not None:
            on_leave()
        raise uw.ExitMainLoop()

    button = uw.AttrMap(
        uw.Button("Leave Running In Background", on_press=leave_running),
        None, "button focus",
    )
    footer = uw.Pile([div, uw.Padding(button, left=2)])
    return uw.Frame(uw.Filler(body, "top"), header=uw.Pile(header),
                    footer=footer, focus_part="footer")

def monitor(workbench_file: str):
    job_id = wb.get_job_id(workbench_file)
    left_running = False
    ended_message = None

    def leave_running():
        nonlocal left_running
        left_running = True

    def UI(loop = None, data = None):
        nonlocal ended_message
        try:
            info = q.info(job_id)
        except q.JobNotActiveError as error:
            ended_message = str(error)
            if loop is not None:
                raise uw.ExitMainLoop()
            return
        except RuntimeError as error:
            def leave(_):
                leave_running()
                raise uw.ExitMainLoop()

            ui = uw.Frame(
                uw.Filler(uw.Text(f"{error}\nRetrying in 10 seconds."), "top"),
                footer=uw.Button("Leave Running In Background", on_press=leave),
                focus_part="footer",
            )
        else:
            instance = wb.running_container_instance(workbench_file, job_id) if info["state"] == "R" else None
            ssh_info = wb.running_container_ssh(workbench_file, job_id) if instance else None
            simple_ssh_info = wb.running_simple_ssh(workbench_file, job_id) if info["state"] == "R" else None
            ui = build_ui(
                info, instance, ssh_info, on_leave=leave_running, simple_ssh_info=simple_ssh_info
            )

        if loop is None:
            loop = uw.MainLoop(ui, palette = palette, handle_mouse = False)
            start_fill(loop)
            loop.set_alarm_in(10, UI)
            loop.run()
        else:
            loop.widget = ui
            loop.set_alarm_in(10, UI)
            start_fill(loop)
            return loop
    
    try:
        UI()
    except KeyboardInterrupt:
        pass
    if ended_message:
        print(
            f"{ended_message}\nCheck the PBS job output in ~/pbs-workbench/logs/ "
            f"or query job history with qstat -x -f {job_id}.",
            file=sys.stderr,
        )
        return
    if left_running:
        print(job_id.rstrip())
    print(
        "Run 'job monitor' to monitor, 'job end' to stop the job, or "
        "'job ssh-config' for SSH connection details.",
        file=sys.stderr,
    )


