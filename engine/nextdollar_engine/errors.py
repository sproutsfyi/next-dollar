class NextDollarError(Exception):
    """An error the user can act on. ``code`` is stable; the message is plain language."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
