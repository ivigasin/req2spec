class ToolError(Exception):
    """An external tool is missing, crashed, timed out or returned unparsable output."""


class GateError(Exception):
    """A gate refused to proceed."""


class Unverifiable(GateError):
    """The gate cannot be checked here (no trusted key, shallow or grafted history, tag not present
    locally). Not a verdict on the approval: callers must neither upgrade nor downgrade on it."""
