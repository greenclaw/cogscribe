def route_key(arg):
    """prototype, branch dispatch-memo"""
    if isinstance(arg, list):
        arg = tuple(route_key(a) for a in arg)
    return arg
