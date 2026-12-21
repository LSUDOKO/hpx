# Copyright (c) 2026 Arpet
# SPDX-License-Identifier: BSL-1.0
import argparse
import datetime
import hashlib
from pathlib import Path
import shlex
import subprocess
import sys

parser = argparse.ArgumentParser()
parser.add_argument("mode", choices=("baseline", "fixed", "all", "repeat", "clang"))
parser.add_argument("build", type=Path)
parser.add_argument("source", type=Path)
parser.add_argument("log", type=Path)
parser.add_argument("--baseline-child", type=Path)
args = parser.parse_args()
fixture = args.source / "libs/core/process_local/tests/unit/pidfd_launch.cpp"
commit = subprocess.check_output(
    ["git", "-C", str(args.source), "rev-parse", "HEAD"], text=True
).strip()
if args.mode == "baseline":
    original = subprocess.check_output([
        "git", "-C", str(args.source), "show",
        "b77f97a2a2:libs/core/process_local/src/posix/child_u.cpp",
    ])
    if args.baseline_child is None or args.baseline_child.read_bytes() != original:
        sys.exit("Baseline source does not match the original PR #8793 commit.")

command = ["ctest", "--test-dir", str(args.build)]
if args.mode == "baseline":
    command += ["-R", "^pidfd_launch$", "--output-on-failure"]
elif args.mode == "fixed":
    command += ["-R", "tests.unit.modules.process_local.pidfd_launch$", "-V"]
elif args.mode == "repeat":
    command += ["-R", "tests.unit.modules.process_local.pidfd_launch$",
                "--repeat", "until-fail:10", "--output-on-failure"]
elif args.mode == "all":
    command += ["-R", "tests.unit.modules.process_local."
                "(pidfd_launch|wait_for_exit_for|failed_launch|process_group)$",
                "--output-on-failure"]
else:
    command += ["--output-on-failure"]

labels = {
    "baseline": "Original PR #8793 child implementation; native module harness",
    "fixed": "Fixed launch implementation; actual HPX CMake target (GCC 16)",
    "all": "Four actual HPX CMake process tests (GCC 16)",
    "repeat": "Actual HPX launch regression, ten consecutive runs (GCC 16)",
    "clang": "Process module and four native tests compiled with Clang 23",
}
print(labels[args.mode], flush=True)
print("Captured:", datetime.datetime.now().astimezone().isoformat(), flush=True)
print("Fixture source commit:", commit, flush=True)
print("Identical fixture SHA256:", hashlib.sha256(fixture.read_bytes()).hexdigest(),
      flush=True)
print("$", shlex.join(command), flush=True)
result = subprocess.run(command, stdout=subprocess.PIPE,
                        stderr=subprocess.STDOUT, text=True, timeout=180)
args.log.write_text(result.stdout)
if args.mode in ("baseline", "fixed"):
    print("Output excerpt; the full, unedited output is saved beside this image.")
    handshake_count = 0
    assertion_count = 0
    for line in result.stdout.splitlines():
        if "Handshake error" in line:
            handshake_count += 1
            if handshake_count <= 2:
                print(line)
        elif "failed in function 'test_poll_failure'" in line:
            assertion_count += 1
            if assertion_count <= 2:
                print(line)
        elif any(marker in line for marker in (
            "test_execute_failure", "Repeated launch failures:",
            "Public execute:", "sanity checks", "tests passed",
            "Total Test time", "Test #", "Errors while running CTest",
            "Group probe error", "test_group_probe_failure",
        )):
            print(line)
else:
    print(result.stdout, end="")
print("Actual ctest exit status:", result.returncode)
print("Baseline test cleanup=1 means the TEST collected a returned child.")
expected = 8 if args.mode == "baseline" else 0
sys.exit(0 if result.returncode == expected else 1)
