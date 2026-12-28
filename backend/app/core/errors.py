class Problem(Exception):
    def __init__(self, status, code, message, **details):
        self.status = status
        self.error = dict(code=code, message=message, **details)


class StartupError(Exception):
    pass
