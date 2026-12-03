"""Errors and notes carry a code and parameters; the interface turns them into text."""


class Problem(ValueError):
    """Something the user can fix. The interface translates `code`."""

    def __init__(self, code, **params):
        super().__init__(code)
        self.code = code
        self.params = params


def note(code, **params):
    return {'code': code, **params}
