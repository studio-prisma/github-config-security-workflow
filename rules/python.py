# Test cases for rules/python.yaml. Run: semgrep --test rules/
import logging
import os
import subprocess

log = logging.getLogger(__name__)


def run(command, name, api_key, password):
    # ruleid: own.python.shell-true-with-variable
    subprocess.run(command, shell=True, check=True)
    # ruleid: own.python.shell-true-with-variable
    subprocess.check_output(f"ls {name}", shell=True)
    # ruleid: own.python.shell-true-with-variable
    os.system("rm -rf " + name)
    # ok: own.python.shell-true-with-variable
    subprocess.run(["ls", name], check=True)
    # ok: own.python.shell-true-with-variable
    subprocess.run("ls -la", shell=True, check=True)

    # ruleid: own.python.secret-in-log
    logging.info("key %s", api_key)
    # ruleid: own.python.secret-in-log
    log.debug(f"password={password}")
    # ok: own.python.secret-in-log
    log.info("key has %d characters", len(api_key))
    # ok: own.python.secret-in-log
    log.info("user %s logged in", name)
