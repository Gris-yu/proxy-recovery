class RecoveryError(Exception):
    """Safe public error; never embed command output or credential values."""

    def __init__(self, code: str, retryable: bool = False):
        self.code = code
        self.retryable = retryable
        super().__init__(code)
