from bridge_bot.startup.before import data_store


async def save2db2(data: dict, db: str):
    """Saves a dict (bot.group_dict, "groups" etc.); only changed entries are written"""
    await data_store.save(db, data)
