# Changelog

## [2.3.1] - 2026-12-03

- Handle completed jobs and retry PBS query failures in the monitor.
- Resolve Simple SSH connections by profile so configurations can be reused.
- Replace `job ssh-config --login` with `--simple`, detect the login hostname,
  and double-quote the remote proxy command.

## [2.3.0] - 2026-12-03

- Add Apptainer container profiles and VS Code Remote-SSH support.
- Add Simple SSH for compute nodes and containers, with a login-node proxy.
- Discover PBS queues and allow configuring the default queue; make projects optional.
- Improve profile editing, job monitoring, and installation documentation.
- Use the PBS submission directory as the job working directory.

## [2.2.1] - 2026-10-16

- `job monitor` displays a one-liner to start a jupyter lab session.

## [2.2.0] - 2026-09-24

### Added 

- `job api` now has a global option `--timeout` to set the maximum wait for PBS commands. For example `job api --timeout 2 start` will return an exception if `qsub` does not respond after 2 seconds. The default value is 10 seconds. 

- These release notes. 

