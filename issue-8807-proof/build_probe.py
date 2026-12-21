#  Copyright (c) 2026 Arpit Singh
#
#  SPDX-License-Identifier: BSL-1.0
#  Distributed under the Boost Software License, Version 1.0. (See accompanying
#  file LICENSE_1_0.txt or copy at http://www.boost.org/LICENSE_1_0.txt)

import pathlib
import shlex
import subprocess
import sys

build = pathlib.Path(sys.argv[1]).resolve()
source = pathlib.Path(sys.argv[2]).resolve()
output = source.parent
commands = subprocess.check_output(
    ["ninja", "-C", str(build), "-t", "commands", "named_target_policy_test"],
    text=True,
).splitlines()
compile_line = next(
    line for line in commands
    if "named_target_policy.cpp" in line and " -c " in line
)
compile_args = shlex.split(compile_line)
old_object = compile_args[compile_args.index("-o") + 1]
new_object = str(output / "named_target_loss.o")
for index, arg in enumerate(compile_args):
    if arg.endswith("/named_target_policy.cpp"):
        compile_args[index] = str(source)
    elif arg == old_object:
        compile_args[index] = new_object
    elif arg.endswith("named_target_policy.cpp.o.d"):
        compile_args[index] = str(output / "named_target_loss.o.d")

print("$ " + shlex.join(compile_args), flush=True)
subprocess.run(compile_args, cwd=build, check=True)
link_line = next(
    line for line in reversed(commands)
    if " -o bin/named_target_policy_test" in line
)
link_args = shlex.split(link_line)
while link_args and link_args[0] in (":", "&&"):
    link_args.pop(0)
if "&&" in link_args:
    link_args = link_args[:link_args.index("&&")]
for index, arg in enumerate(link_args):
    if arg == old_object:
        link_args[index] = new_object
    elif arg == "bin/named_target_policy_test":
        link_args[index] = str(output / "named_target_loss")
print("$ " + shlex.join(link_args), flush=True)
subprocess.run(link_args, cwd=build, check=True)
