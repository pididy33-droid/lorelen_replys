import os

BOT_TOKEN: str = os.environ.get("BOT_TOKEN", "")
GROUP_ID: int = int(os.environ.get("GROUP_ID", "0"))
ANTISPAM_DELAY: int = 3
