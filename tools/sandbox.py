import os


def sandbox(command, mounts, *, gpu=False, cwd="/tmp", env=None):
    args = [
        "/usr/bin/bwrap", "--unshare-all", "--unshare-user", "--disable-userns", "--cap-drop", "ALL",
        "--new-session", "--die-with-parent", "--clearenv",
        "--ro-bind", "/usr", "/usr", "--symlink", "usr/lib", "/lib", "--symlink", "usr/lib", "/lib64",
        "--symlink", "usr/bin", "/bin", "--proc", "/proc", "--dev", "/dev",
        "--tmpfs", "/tmp", "--tmpfs", "/home",
    ]
    if gpu:
        for path in ("/dev/nvidiactl", "/dev/nvidia-uvm", "/dev/nvidia0"):
            args.extend(["--dev-bind", path, path])
        for path in ("/sys/module/nvidia/initstate", "/sys/module/nvidia_uvm/initstate",
                     "/sys/devices/system/memory/block_size_bytes"):
            args.extend(["--ro-bind-try", path, path])
    variables = {"PATH": os.defpath, "HOME": "/home", "LANG": "C.UTF-8", **(env or {})}
    for name, value in variables.items():
        args.extend(["--setenv", name, value])
    return [*args, *mounts, "--chdir", cwd, "--", *command]
