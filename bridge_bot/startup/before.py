from importlib.metadata import version

from bridge_bot import LOGS, bot, conf, os, sys, version_file
from bridge_bot.utils.os_utils import file_exists
from bridge_bot.utils.store import open_store

LOGS.info("=" * 30)
LOGS.info(f"Python version: {sys.version.split()[0]}")
LOGS.info(f"Neonize version: {version('neonize')}")
LOGS.info(f"Telethon version: {version('telethon')}")

vmsg = f"Warning: {version_file} is missing!"
if file_exists(version_file):
    with open(version_file, "r") as file:
        ver = file.read().strip()
    vmsg = f"Bot version: {ver}"

LOGS.info(f"Branch: {bot.repo_branch or 'Unknown!'}")
LOGS.info(vmsg)

if os.path.isdir("/one"):
    bot.docker_deployed = True
    LOGS.info("Docker: Yes")

LOGS.info("=" * 30)


# Fills the bot's dicts; save2db2 saves through it
data_store = open_store()
