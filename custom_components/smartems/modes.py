"""Selections persist. Arming never does."""
MODULES = ("ev","battery","solar")


def modes(config):
    return {key:config.get(key+"_mode_setting","simulation") for key in MODULES}


def selected(config):
    return tuple(k for k,v in modes(config).items() if v=="real")
