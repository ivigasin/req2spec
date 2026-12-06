class ToolError(Exception):
    """An external tool is missing, crashed, timed out or returned unparsable output."""


class GateError(Exception):
    """A gate refused to proceed."""
